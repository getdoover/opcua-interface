import logging
from datetime import datetime, timezone

log = logging.getLogger(__name__)


class SubscriptionHandler:
    """Handles OPC UA data change notifications and updates doover tags.

    This class is passed to the asyncua subscription and receives callbacks
    when monitored node values change. It then updates the corresponding
    doover tags via the application reference.
    """

    def __init__(self, app, node_tag_map):
        """Initialize the subscription handler.

        Args:
            app: The OpcuaInterfaceApplication instance for tag operations.
            node_tag_map: Dict mapping OPC UA node ID strings to tag names.
        """
        self.app = app
        self.node_tag_map = node_tag_map

    def datachange_notification(self, node, val, data):
        """Called by asyncua when a subscribed node value changes.

        Args:
            node: The OPC UA node that changed.
            val: The new value.
            data: Additional data change information.
        """
        node_id_str = node.nodeid.to_string()
        tag_name = self.node_tag_map.get(node_id_str)

        if tag_name is None:
            log.warning(f"Received data change for unmapped node: {node_id_str}")
            return

        try:
            # Convert value to a JSON-serializable type
            value = self._convert_value(val)

            # Update the doover tag
            self.app.set_tag(f"opcua/{tag_name}", value)

            # Track the update timestamp
            self.app.set_tag(f"opcua/{tag_name}_updated_at", datetime.now(timezone.utc).isoformat())

            if self.app.config.debug_enabled.value:
                log.debug(f"Subscription update: {node_id_str} -> {tag_name} = {value}")

            # Store for channel publishing (picked up by main loop)
            self.app.pending_channel_updates[tag_name] = {
                "node_id": node_id_str,
                "tag_name": tag_name,
                "value": value,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }

        except Exception as e:
            log.error(f"Error processing data change for {node_id_str}: {e}")

    @staticmethod
    def _convert_value(val):
        """Convert an OPC UA value to a JSON-serializable Python type."""
        if val is None:
            return None
        if isinstance(val, (bool, int, float, str)):
            return val
        if isinstance(val, bytes):
            return val.hex()
        if isinstance(val, datetime):
            return val.isoformat()
        if isinstance(val, (list, tuple)):
            return [SubscriptionHandler._convert_value(v) for v in val]
        # Fall back to string representation
        return str(val)
