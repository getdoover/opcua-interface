from pathlib import Path

from pydoover import config


def _create_node_mapping_element():
    """Create a config.Object representing a single node mapping."""
    mapping = config.Object("Node Mapping", description="OPC UA node-to-tag mapping")
    mapping.add_elements(
        config.String(
            "Node ID",
            description="OPC UA NodeId string (e.g., 'ns=2;i=4' or 'ns=2;s=MyVariable')",
        ),
        config.String(
            "Tag Name",
            description="Doover tag name to map this node to",
        ),
        config.Enum(
            "Direction",
            choices=["read", "write", "readwrite"],
            default="read",
            description="Data direction: read (OPC UA -> tag), write (tag -> OPC UA), readwrite (both)",
        ),
        config.Number(
            "Poll Interval",
            default=0.0,
            description="Per-node poll override in seconds (0 = use subscription)",
        ),
    )
    return mapping


class OpcuaInterfaceConfig(config.Schema):
    def __init__(self):
        self.server_url = config.String(
            "Server URL",
            description="OPC UA server endpoint URL (e.g., opc.tcp://192.168.1.100:4840)",
        )

        self.security_mode = config.Enum(
            "Security Mode",
            choices=["none", "sign", "sign_and_encrypt"],
            default="none",
            description="OPC UA security mode",
        )

        self.security_policy = config.Enum(
            "Security Policy",
            choices=["none", "Basic256Sha256", "Aes128Sha256RsaOaep"],
            default="none",
            description="OPC UA security policy",
        )

        self.auth_method = config.Enum(
            "Authentication Method",
            choices=["anonymous", "username_password", "certificate"],
            default="anonymous",
            description="OPC UA authentication method",
        )

        self.username = config.String(
            "Username",
            default="",
            description="Username for username/password authentication",
        )

        self.password = config.String(
            "Password",
            default="",
            description="Password for username/password authentication",
        )

        self.node_mappings = config.Array(
            "Node Mappings",
            element=_create_node_mapping_element(),
            description="List of OPC UA node-to-tag mappings",
        )

        self.subscription_interval = config.Number(
            "Subscription Interval",
            default=500.0,
            description="Default subscription publishing interval in milliseconds",
        )

        self.poll_interval = config.Number(
            "Poll Interval",
            default=5.0,
            description="Default polling interval in seconds for nodes not using subscriptions",
        )

        self.reconnect_interval = config.Number(
            "Reconnect Interval",
            default=10.0,
            description="Seconds to wait before reconnection attempt",
        )

        self.max_reconnect_attempts = config.Integer(
            "Max Reconnect Attempts",
            default=0,
            description="Maximum reconnection attempts (0 = unlimited)",
        )

        self.publish_to_channel = config.Boolean(
            "Publish to Channel",
            default=False,
            description="Whether to publish OPC UA value changes to a data channel",
        )

        self.channel_name = config.String(
            "Channel Name",
            default="opcua_data",
            description="Channel name for publishing value changes",
        )

        self.debug_enabled = config.Boolean(
            "Debug Enabled",
            default=False,
            description="Enable verbose debug logging",
        )


def export():
    OpcuaInterfaceConfig().export(
        Path(__file__).parents[2] / "doover_config.json", "opcua_interface"
    )


if __name__ == "__main__":
    export()
