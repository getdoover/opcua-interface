import json
import logging
import time
from datetime import datetime, timezone

from pydoover.docker import Application

from .app_config import OpcuaInterfaceConfig
from .app_state import OpcuaInterfaceState
from .opcua_client import OpcuaClient

log = logging.getLogger(__name__)


class OpcuaInterfaceApplication(Application):
    """OPC UA interface application that bridges OPC UA devices and the doover tag system.

    This application connects to an OPC UA server, subscribes to configured nodes
    for real-time data change notifications, supports polling for nodes where
    subscriptions are not suitable, and handles write requests from other doover
    apps via the tag system.
    """

    config: OpcuaInterfaceConfig
    loop_target_period = 2

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        self.state = None
        self.opcua_client = None
        self.last_poll_times = {}
        self.pending_channel_updates = {}
        self.last_channel_publish = 0

    async def setup(self):
        """Initialize the state machine and OPC UA client."""
        self.state = OpcuaInterfaceState(app=self)
        self.opcua_client = OpcuaClient(app=self)

        await self.set_tag("opcua/status", "initializing")
        log.info("OPC UA Interface application initialized")

    async def main_loop(self):
        """Main application loop - manages connection and data flow.

        On each iteration:
        1. Spin the state machine to handle automatic transitions
        2. Attempt connection if in 'connecting' state
        3. Poll nodes that require polling
        4. Check for and process write requests
        5. Publish channel data if enabled
        6. Update status tags
        """
        current_state = await self.state.spin_state()

        # Handle connection lifecycle based on state
        if current_state == "connecting":
            await self._handle_connecting()

        elif current_state == "connected":
            await self._handle_connected()

        elif current_state == "reconnecting":
            await self._handle_reconnecting()

        # Update status tags
        await self.set_tag("opcua/status", current_state)
        await self.set_tag("opcua/last_loop", datetime.now(timezone.utc).isoformat())

        if self.config.debug_enabled.value:
            log.debug(f"Loop complete. State: {current_state}")

    async def _handle_connecting(self):
        """Attempt to connect to the OPC UA server."""
        try:
            await self.opcua_client.connect()

            # Set up node subscriptions and polling
            node_mappings = self.config.node_mappings.elements
            if node_mappings:
                await self.opcua_client.setup_nodes(node_mappings)

            await self.state.connection_success()
            await self.set_tag("opcua/connected_at", datetime.now(timezone.utc).isoformat())
            await self.set_tag("opcua/error", None)

        except Exception as e:
            log.error(f"Connection failed: {e}")
            await self.set_tag("opcua/error", str(e))

            max_attempts = self.config.max_reconnect_attempts.value or 0
            if max_attempts > 0 and self.state.reconnect_count >= max_attempts:
                await self.state.connection_failed()
            else:
                # Stay in connecting state; the timeout will handle failure
                # Clean up any partial connection
                await self.opcua_client.disconnect()

    async def _handle_connected(self):
        """Handle operations while connected: polling, writes, channel publishing."""
        try:
            # Poll nodes that need polling
            await self._poll_nodes()

            # Process write requests
            await self._process_write_requests()

            # Publish to channel if enabled
            if self.config.publish_to_channel.value:
                await self._publish_channel_data()

        except ConnectionError as e:
            log.error(f"Connection error during operation: {e}")
            await self.set_tag("opcua/error", str(e))
            await self.opcua_client.disconnect()
            await self.state.connection_lost()

        except Exception as e:
            log.error(f"Error during connected operations: {e}")
            await self.set_tag("opcua/error", str(e))
            # For non-connection errors, try to stay connected
            # but if the client is no longer usable, transition
            if not self.opcua_client.is_connected:
                await self.opcua_client.disconnect()
                await self.state.connection_lost()

    async def _handle_reconnecting(self):
        """Attempt to reconnect to the OPC UA server."""
        try:
            # Wait for the configured reconnect interval
            reconnect_interval = self.config.reconnect_interval.value or 10
            if self.state.reconnect_count > 1:
                # Already waited on previous iterations
                pass

            # Clean up old connection
            await self.opcua_client.disconnect()

            # Try to reconnect
            await self.opcua_client.connect()

            # Re-setup nodes
            node_mappings = self.config.node_mappings.elements
            if node_mappings:
                await self.opcua_client.setup_nodes(node_mappings)

            await self.state.reconnection_success()
            await self.set_tag("opcua/connected_at", datetime.now(timezone.utc).isoformat())
            await self.set_tag("opcua/error", None)
            log.info("Reconnection successful")

        except Exception as e:
            log.error(f"Reconnection failed: {e}")
            await self.set_tag("opcua/error", str(e))

            max_attempts = self.config.max_reconnect_attempts.value or 0
            if max_attempts > 0 and self.state.reconnect_count >= max_attempts:
                log.error(f"Max reconnect attempts ({max_attempts}) reached")
                await self.state.reconnect_failed()

    async def _poll_nodes(self):
        """Read polled nodes at their configured intervals."""
        now = time.time()
        default_poll_interval = self.config.poll_interval.value or 5.0

        # Check if any polled nodes need reading
        needs_poll = False
        for node_id_str, (_node, _tag, interval) in self.opcua_client.polled_nodes.items():
            effective_interval = interval if interval > 0 else default_poll_interval
            last_poll = self.last_poll_times.get(node_id_str, 0)
            if now - last_poll >= effective_interval:
                needs_poll = True
                break

        if not needs_poll:
            return

        try:
            results = await self.opcua_client.read_polled_nodes()

            for tag_name, value in results.items():
                await self.set_tag(f"opcua/{tag_name}", value)
                await self.set_tag(
                    f"opcua/{tag_name}_updated_at",
                    datetime.now(timezone.utc).isoformat(),
                )

                # Queue for channel publishing
                self.pending_channel_updates[tag_name] = {
                    "node_id": self._get_node_id_for_tag(tag_name),
                    "tag_name": tag_name,
                    "value": value,
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                }

            # Update poll timestamps
            for node_id_str in self.opcua_client.polled_nodes:
                self.last_poll_times[node_id_str] = now

        except Exception as e:
            log.error(f"Error during polling: {e}")
            # If polling fails due to connection issue, transition state
            if not self.opcua_client.is_connected:
                raise ConnectionError(f"Lost connection during polling: {e}")

    async def _process_write_requests(self):
        """Check for pending write requests in tags and execute them."""
        for tag_name, node in self.opcua_client.writable_nodes.items():
            request_tag = f"opcua/write_request_{tag_name}"
            request = self.get_tag(request_tag)

            if request is not None:
                log.info(f"Processing write request for {tag_name}: {request}")

                success = await self.opcua_client.write_node(tag_name, request)

                # Clear the request tag
                await self.set_tag(request_tag, None)

                # Update status
                await self.set_tag(f"opcua/write_status_{tag_name}", {
                    "success": success,
                    "requested_value": request,
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                })

                if success:
                    # Read back the value to confirm
                    try:
                        readback = await node.read_value()
                        from .subscription import SubscriptionHandler
                        converted = SubscriptionHandler._convert_value(readback)
                        await self.set_tag(f"opcua/{tag_name}", converted)
                    except Exception as e:
                        log.warning(f"Could not read back value after write for {tag_name}: {e}")

    async def _publish_channel_data(self):
        """Publish pending value changes to the configured data channel."""
        if not self.pending_channel_updates:
            return

        channel_name = self.config.channel_name.value or "opcua_data"

        try:
            # Batch all pending updates into a single channel message
            payload = {
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "updates": list(self.pending_channel_updates.values()),
            }

            await self.device_agent.publish_to_channel_async(
                channel_name, json.dumps(payload)
            )

            if self.config.debug_enabled.value:
                log.debug(
                    f"Published {len(self.pending_channel_updates)} update(s) "
                    f"to channel '{channel_name}'"
                )

            # Clear pending updates
            self.pending_channel_updates.clear()

        except Exception as e:
            log.error(f"Error publishing to channel '{channel_name}': {e}")

    def _get_node_id_for_tag(self, tag_name):
        """Look up the OPC UA node ID string for a given tag name."""
        for node_id_str, (_node, tname, _interval) in self.opcua_client.polled_nodes.items():
            if tname == tag_name:
                return node_id_str
        for node_id_str, node in self.opcua_client.monitored_nodes.items():
            if self.opcua_client.handler and self.opcua_client.handler.node_tag_map.get(node_id_str) == tag_name:
                return node_id_str
        return "unknown"
