# Build Plan

## App Summary
- Name: opcua-interface
- Type: docker
- Description: Allows other doover apps to communicate to devices via OPC UA protocol by reading/writing to the tag system

## External Integration
- Service: OPC UA server (via `asyncua` Python library, formerly `opcua-asyncio`)
- Documentation: https://opcua-asyncio.readthedocs.io/en/latest/
- Authentication: OPC UA supports anonymous, username/password, and certificate-based security. Configuration should allow the user to select the method and provide credentials.
- Python Package: `asyncua` (PyPI: https://pypi.org/project/asyncua/)

## Data Flow
- **Inputs**:
  - OPC UA server node values (read via subscriptions and polling)
  - Write requests from other doover apps via the tag system (other apps set tags that this app reads and forwards as OPC UA write commands)
  - Configuration: OPC UA server URL, node mappings, polling interval, security settings
- **Processing**:
  - Connect to one or more OPC UA server endpoints
  - Subscribe to configured OPC UA nodes for data change notifications
  - On data change: update corresponding doover tags so other apps can read them
  - On write request: read pending write requests from tags, execute OPC UA write operations, and update status tags
  - Manage connection lifecycle (connect, reconnect on failure, graceful disconnect)
- **Outputs**:
  - Doover tags containing current OPC UA node values (readable by other apps via `get_tag()` with `app_key`)
  - Status tags: connection state, last update timestamps, error information
  - Channel data: publish OPC UA value changes to channels for logging/streaming

## Configuration Schema

| Field | Type | Required | Default | Description |
|-------|------|----------|---------|-------------|
| `server_url` | String | yes | - | OPC UA server endpoint URL (e.g., `opc.tcp://192.168.1.100:4840`) |
| `security_mode` | Enum | no | `none` | Security mode: `none`, `sign`, `sign_and_encrypt` |
| `security_policy` | Enum | no | `none` | Security policy: `none`, `Basic256Sha256`, `Aes128Sha256RsaOaep` |
| `auth_method` | Enum | no | `anonymous` | Authentication method: `anonymous`, `username_password`, `certificate` |
| `username` | String | no | - | Username for username/password auth |
| `password` | String | no | - | Password for username/password auth |
| `node_mappings` | Array | yes | - | List of OPC UA node-to-tag mappings |
| `node_mappings[].node_id` | String | yes | - | OPC UA NodeId string (e.g., `ns=2;i=4` or `ns=2;s=MyVariable`) |
| `node_mappings[].tag_name` | String | yes | - | Doover tag name to map this node to |
| `node_mappings[].direction` | Enum | no | `read` | Data direction: `read` (OPC UA -> tag), `write` (tag -> OPC UA), `readwrite` (both) |
| `node_mappings[].poll_interval` | Number | no | `0` | Per-node poll override in seconds (0 = use subscription) |
| `subscription_interval` | Number | no | `500` | Default subscription publishing interval in milliseconds |
| `poll_interval` | Number | no | `5.0` | Default polling interval in seconds for nodes not using subscriptions |
| `reconnect_interval` | Number | no | `10` | Seconds to wait before reconnection attempt |
| `max_reconnect_attempts` | Integer | no | `0` | Max reconnection attempts (0 = unlimited) |
| `publish_to_channel` | Boolean | no | `false` | Whether to publish OPC UA value changes to a data channel |
| `channel_name` | String | no | `opcua_data` | Channel name for publishing value changes |
| `debug_enabled` | Boolean | no | `false` | Enable verbose debug logging |

## UI Elements

N/A - This app has `has_ui: false`. No UI variables, parameters, or actions are needed. Other doover apps interact with this app exclusively through the tag system.

## Documentation Chunks

### Required Chunks
- `config-schema.md` - Configuration types and patterns (Enum, Array of Objects, nested config)
- `docker-application.md` - Application class structure, lifecycle, loop control
- `docker-project.md` - Entry point, Dockerfile, pyproject.toml, simulator setup

### Recommended Chunks
- `tags-channels.md` - Core to this app: reading/writing tags, cross-app tag access, channel publishing
- `docker-advanced.md` - State machine for connection lifecycle, async worker for OPC UA client, error recovery patterns
- `doover-config.md` - Application metadata, `depends_on` configuration

### Discovery Keywords
opcua, opc-ua, asyncua, subscription, node, tag, channel, publish, state machine, reconnect, connection, async, worker, security, certificate, polling, write, read, bidirectional, interface, protocol, gateway, bridge

## Implementation Notes

### Architecture

The application acts as a **bridge/gateway** between OPC UA devices and the doover tag system. It runs as a Docker device app with a main loop that:

1. Maintains an `asyncua.Client` connection to the OPC UA server
2. Uses OPC UA subscriptions for efficient real-time reads (data change notifications)
3. Falls back to polling for nodes where subscriptions are not suitable
4. Checks for pending write requests in tags and executes OPC UA write operations
5. Publishes updated values back to doover tags for consumption by other apps

### State Machine Design

Use a state machine to manage the OPC UA connection lifecycle:

| State | Description | Timeout | On Timeout |
|-------|-------------|---------|------------|
| `disconnected` | Not connected, initial state | - | - |
| `connecting` | Attempting connection | 30s | `connection_failed` |
| `connected` | Connected, subscriptions active | - | - |
| `reconnecting` | Lost connection, attempting recovery | 30s | `reconnect_failed` |
| `error` | Unrecoverable error | 60s | `reset` |

Transitions:
- `disconnected` -> `connecting` (on startup or reset)
- `connecting` -> `connected` (connection successful)
- `connecting` -> `error` (connection_failed after max retries)
- `connected` -> `reconnecting` (on connection loss)
- `reconnecting` -> `connected` (reconnection successful)
- `reconnecting` -> `error` (reconnect_failed after max retries)
- `error` -> `disconnected` (reset)

### Key Implementation Patterns

1. **OPC UA Client as Async Worker**: Run the `asyncua.Client` connection management in the main loop. Use `async with Client(url)` pattern for connection lifecycle. The `asyncua` library is natively async, so it integrates well with the doover `Application` async `main_loop()`.

2. **Subscription Handler**: Implement a `SubscriptionHandler` class with a `datachange_notification(node, val, data)` callback. When a value changes, immediately update the corresponding doover tag via `set_tag()`.

3. **Write Request Pattern**: For writable nodes, other apps set a tag like `write_request_{tag_name}` with the desired value. The main loop checks for pending write requests, executes `node.write_value()`, clears the request tag, and updates a status tag.

4. **Node ID Parsing**: Use `ua.NodeId.from_string()` to parse node IDs from configuration strings. Support both numeric (`ns=2;i=4`) and string (`ns=2;s=MyVar`) formats.

5. **Error Recovery**: Wrap OPC UA operations in try/except. On `ConnectionError` or similar, transition state machine to `reconnecting`. Log errors and update status tags so monitoring apps can detect issues.

6. **Tag Naming Convention**: Map OPC UA nodes to tags using the configured `tag_name` from `node_mappings`. Prefix with a namespace if needed to avoid collisions (e.g., `opcua/{tag_name}`).

### External Packages Needed

- `asyncua` - OPC UA client library (add to `pyproject.toml` dependencies)
- `cryptography` - Required by asyncua for security modes (transitive dependency of asyncua)

### Main Loop Interval Recommendation

- `loop_target_period = 2` - Balance between responsiveness for write requests and CPU usage. OPC UA subscriptions handle real-time reads asynchronously; the main loop primarily handles write request checking, status updates, and connection health monitoring.

### Simulator Design

The simulator should run a local OPC UA server (using `asyncua.Server`) that exposes sample nodes matching the expected configuration. This enables local testing without a real OPC UA device.

### File Structure Plan

```
src/opcua_interface/
    __init__.py          - Entry point (already exists)
    application.py       - Main OpcuaInterfaceApplication class
    app_config.py        - OpcuaInterfaceConfig schema
    app_state.py         - Connection state machine
    opcua_client.py      - OPC UA client wrapper (connect, subscribe, read, write)
    subscription.py      - SubscriptionHandler for data change notifications
```

### Key API Reference (asyncua)

```python
from asyncua import Client, ua

# Connect
client = Client(url="opc.tcp://host:4840")
await client.connect()

# Get node
node = client.get_node(ua.NodeId.from_string("ns=2;i=4"))
# or
node = client.get_node("ns=2;s=MyVariable")

# Read value
value = await node.read_value()

# Write value (type must match server expectation)
await node.write_value(42.0)

# Subscribe to changes
handler = SubscriptionHandler()
subscription = await client.create_subscription(500, handler)
await subscription.subscribe_data_change([node1, node2])

# Cleanup
await subscription.delete()
await client.disconnect()
```
