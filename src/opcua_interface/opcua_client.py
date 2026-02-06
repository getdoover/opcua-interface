import logging

from asyncua import Client, ua
from asyncua.crypto.security_policies import SecurityPolicyBasic256Sha256

from .subscription import SubscriptionHandler

log = logging.getLogger(__name__)


# Map config string values to asyncua enums
SECURITY_MODE_MAP = {
    "none": ua.MessageSecurityMode.None_,
    "sign": ua.MessageSecurityMode.Sign,
    "sign_and_encrypt": ua.MessageSecurityMode.SignAndEncrypt,
}

SECURITY_POLICY_MAP = {
    "none": None,
    "Basic256Sha256": SecurityPolicyBasic256Sha256,
    "Aes128Sha256RsaOaep": "Aes128Sha256RsaOaep",
}


class OpcuaClient:
    """Wrapper around asyncua.Client for OPC UA operations.

    Manages the client connection lifecycle, subscriptions, and
    read/write operations against the OPC UA server.
    """

    def __init__(self, app):
        """Initialize the OPC UA client wrapper.

        Args:
            app: The OpcuaInterfaceApplication instance.
        """
        self.app = app
        self.client = None
        self.subscription = None
        self.handler = None
        self.monitored_nodes = {}  # node_id_str -> ua.Node
        self.polled_nodes = {}  # node_id_str -> (ua.Node, tag_name)
        self.writable_nodes = {}  # tag_name -> ua.Node

    async def connect(self):
        """Connect to the OPC UA server and configure security.

        Raises:
            Exception: If connection fails.
        """
        config = self.app.config
        url = config.server_url.value

        log.info(f"Connecting to OPC UA server: {url}")
        self.client = Client(url=url)

        # Configure security
        security_mode = config.security_mode.value
        if security_mode and security_mode != "none":
            security_policy = config.security_policy.value
            mode = SECURITY_MODE_MAP.get(security_mode, ua.MessageSecurityMode.None_)
            policy = SECURITY_POLICY_MAP.get(security_policy)
            if policy and mode != ua.MessageSecurityMode.None_:
                await self.client.set_security_string(
                    f"{policy},{mode},,,,"
                )

        # Configure authentication
        auth_method = config.auth_method.value
        if auth_method == "username_password":
            username = config.username.value
            password = config.password.value
            if username:
                self.client.set_user(username)
            if password:
                self.client.set_password(password)

        await self.client.connect()
        log.info(f"Connected to OPC UA server: {url}")

    async def disconnect(self):
        """Disconnect from the OPC UA server and clean up subscriptions."""
        try:
            if self.subscription is not None:
                try:
                    await self.subscription.delete()
                except Exception as e:
                    log.warning(f"Error deleting subscription: {e}")
                self.subscription = None

            if self.client is not None:
                try:
                    await self.client.disconnect()
                except Exception as e:
                    log.warning(f"Error disconnecting client: {e}")
                self.client = None

        except Exception as e:
            log.error(f"Error during disconnect cleanup: {e}")
        finally:
            self.monitored_nodes.clear()
            self.polled_nodes.clear()
            self.writable_nodes.clear()
            self.handler = None

        log.info("Disconnected from OPC UA server")

    async def setup_nodes(self, node_mappings):
        """Set up node references and subscriptions based on configuration.

        Args:
            node_mappings: List of node mapping config elements, each with
                node_id, tag_name, direction, and poll_interval.
        """
        if self.client is None:
            raise RuntimeError("Client is not connected")

        subscribe_nodes = []
        node_tag_map = {}

        for mapping in node_mappings:
            node_id_str = mapping.node_id.value
            tag_name = mapping.tag_name.value
            direction = mapping.direction.value or "read"
            poll_interval = mapping.poll_interval.value or 0

            try:
                node = self.client.get_node(node_id_str)

                # Categorize nodes by their role
                if direction in ("read", "readwrite"):
                    if poll_interval > 0:
                        # Use polling for this node
                        self.polled_nodes[node_id_str] = (node, tag_name, poll_interval)
                    else:
                        # Use subscription for this node
                        subscribe_nodes.append(node)
                        node_tag_map[node_id_str] = tag_name
                        self.monitored_nodes[node_id_str] = node

                if direction in ("write", "readwrite"):
                    self.writable_nodes[tag_name] = node

                log.info(f"Configured node {node_id_str} -> tag '{tag_name}' (direction={direction})")

            except Exception as e:
                log.error(f"Failed to configure node {node_id_str}: {e}")

        # Create subscription for monitored nodes
        if subscribe_nodes:
            interval_ms = self.app.config.subscription_interval.value or 500
            self.handler = SubscriptionHandler(self.app, node_tag_map)
            self.subscription = await self.client.create_subscription(
                interval_ms, self.handler
            )
            await self.subscription.subscribe_data_change(subscribe_nodes)
            log.info(
                f"Subscribed to {len(subscribe_nodes)} node(s) "
                f"with {interval_ms}ms interval"
            )

    async def read_polled_nodes(self):
        """Read values from polled nodes and update tags.

        Returns:
            Dict of tag_name -> value for nodes that were read.
        """
        results = {}
        for node_id_str, (node, tag_name, _interval) in self.polled_nodes.items():
            try:
                value = await node.read_value()
                converted = SubscriptionHandler._convert_value(value)
                results[tag_name] = converted

                if self.app.config.debug_enabled.value:
                    log.debug(f"Polled {node_id_str} -> {tag_name} = {converted}")

            except Exception as e:
                log.error(f"Error reading polled node {node_id_str}: {e}")
                raise

        return results

    async def write_node(self, tag_name, value):
        """Write a value to a writable OPC UA node.

        Args:
            tag_name: The tag name mapped to the target node.
            value: The value to write.

        Returns:
            True if write succeeded, False otherwise.
        """
        node = self.writable_nodes.get(tag_name)
        if node is None:
            log.warning(f"No writable node found for tag: {tag_name}")
            return False

        try:
            # Read the current data type to write with correct type
            current_variant = await node.read_data_value()
            current_type = current_variant.Value.VariantType if current_variant.Value else None

            if current_type is not None:
                # Cast the value to match the existing type
                value = self._cast_to_variant_type(value, current_type)

            await node.write_value(value)
            log.info(f"Wrote value to {tag_name}: {value}")
            return True

        except Exception as e:
            log.error(f"Error writing to node for tag {tag_name}: {e}")
            return False

    @staticmethod
    def _cast_to_variant_type(value, variant_type):
        """Cast a Python value to match an OPC UA variant type.

        Args:
            value: The Python value to cast.
            variant_type: The ua.VariantType to cast to.

        Returns:
            The cast value.
        """
        type_map = {
            ua.VariantType.Boolean: bool,
            ua.VariantType.Int16: int,
            ua.VariantType.Int32: int,
            ua.VariantType.Int64: int,
            ua.VariantType.UInt16: int,
            ua.VariantType.UInt32: int,
            ua.VariantType.UInt64: int,
            ua.VariantType.Float: float,
            ua.VariantType.Double: float,
            ua.VariantType.String: str,
        }

        cast_fn = type_map.get(variant_type)
        if cast_fn is not None:
            return cast_fn(value)
        return value

    @property
    def is_connected(self):
        """Check if the client appears to be connected."""
        return self.client is not None
