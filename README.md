# OPCUA Interface

<img src="https://raw.githubusercontent.com/getdoover/opcua-interface/main/assets/icon.png" alt="App Icon" style="max-width: 100px;">

**Allows other doover apps to communicate to devices via OPC UA protocol by reading/writing to the tag system**

[![Version](https://img.shields.io/badge/version-0.1.0-blue.svg)](https://github.com/getdoover/opcua-interface)
[![License](https://img.shields.io/badge/license-Apache%202.0-blue.svg)](https://github.com/getdoover/opcua-interface/blob/main/LICENSE)

[Getting Started](#getting-started) | [Configuration](#configuration) | [Developer](https://github.com/getdoover/opcua-interface/blob/main/DEVELOPMENT.md) | [Need Help?](#need-help)

<br/>

## Overview

The OPCUA Interface is a Doover Docker device application that acts as a bridge between OPC UA-enabled industrial devices and the Doover tag system. It connects to an OPC UA server, maps OPC UA nodes to Doover tags, and keeps the tag values synchronised in real time. This enables other Doover apps on the platform to read sensor data, monitor equipment status, and send control commands to OPC UA devices without needing to implement the OPC UA protocol themselves.

The application supports two data acquisition strategies: subscription-based monitoring for low-latency, event-driven updates, and configurable polling for nodes where subscriptions are not suitable. Write operations are also supported, allowing other Doover apps to push values back to OPC UA nodes by writing to designated request tags. A built-in state machine handles the full connection lifecycle, including automatic reconnection with configurable retry logic.

Optionally, all value changes can be published to a Doover data channel as batched JSON messages, making it easy for downstream processors or integrations to consume OPC UA data in bulk.

### Features

- Real-time OPC UA node monitoring via subscription-based data change notifications
- Configurable per-node polling as an alternative to subscriptions
- Bidirectional data flow: read OPC UA values into tags, write tag values back to OPC UA nodes
- Flexible node-to-tag mapping with per-node direction and polling interval overrides
- Robust connection state machine with automatic reconnection and configurable retry limits
- OPC UA security support including signing, encryption, and multiple authentication methods
- Optional bulk publishing of value changes to a Doover data channel
- Debug logging mode for troubleshooting

<br/>

## Getting Started

### Prerequisites

1. An OPC UA server accessible from the device running this application (e.g., `opc.tcp://192.168.1.100:4840`)
2. Knowledge of the OPC UA node IDs you want to monitor or control (e.g., `ns=2;i=4` or `ns=2;s=MyVariable`)
3. A Doover device provisioned on the Doover platform

### Installation

This application is deployed as a Docker container to Doover devices. To install:

1. Add the **OPCUA Interface** app to your device via the Doover platform
2. Configure the app settings (server URL, node mappings, etc.) through the Doover configuration interface
3. The container will be pulled and started automatically on the device

### Quick Start

1. Set the **Server URL** to your OPC UA server endpoint (e.g., `opc.tcp://192.168.1.100:4840`)
2. Add at least one entry to **Node Mappings** with the OPC UA node ID and the desired Doover tag name
3. Leave other settings at their defaults for a basic read-only setup
4. Deploy the app -- it will connect, subscribe to the configured nodes, and begin updating tags

<br/>

## Configuration

| Setting | Description | Default |
|---------|-------------|---------|
| **Server URL** | OPC UA server endpoint URL (e.g., `opc.tcp://192.168.1.100:4840`) | *Required* |
| **Security Mode** | OPC UA security mode (`none`, `sign`, `sign_and_encrypt`) | `none` |
| **Security Policy** | OPC UA security policy (`none`, `Basic256Sha256`, `Aes128Sha256RsaOaep`) | `none` |
| **Authentication Method** | OPC UA authentication method (`anonymous`, `username_password`, `certificate`) | `anonymous` |
| **Username** | Username for username/password authentication | `""` |
| **Password** | Password for username/password authentication | `""` |
| **Node Mappings** | List of OPC UA node-to-tag mappings (see below) | *Required* |
| **Subscription Interval** | Default subscription publishing interval in milliseconds | `500` |
| **Poll Interval** | Default polling interval in seconds for nodes not using subscriptions | `5` |
| **Reconnect Interval** | Seconds to wait before a reconnection attempt | `10` |
| **Max Reconnect Attempts** | Maximum reconnection attempts (0 = unlimited) | `0` |
| **Publish to Channel** | Whether to publish OPC UA value changes to a data channel | `false` |
| **Channel Name** | Channel name for publishing value changes | `opcua_data` |
| **Debug Enabled** | Enable verbose debug logging | `false` |

### Node Mappings

Each entry in the **Node Mappings** array configures how an OPC UA node maps to a Doover tag:

| Field | Description | Default |
|-------|-------------|---------|
| **Node ID** | OPC UA NodeId string (e.g., `ns=2;i=4` or `ns=2;s=MyVariable`) | *Required* |
| **Tag Name** | Doover tag name to map this node to | *Required* |
| **Direction** | Data direction: `read` (OPC UA to tag), `write` (tag to OPC UA), `readwrite` (both) | `read` |
| **Poll Interval** | Per-node poll override in seconds (0 = use subscription instead) | `0` |

### Example Configuration

```json
{
  "server_url": "opc.tcp://192.168.1.100:4840",
  "security_mode": "none",
  "security_policy": "none",
  "authentication_method": "anonymous",
  "node_mappings": [
    {
      "node_id": "ns=2;s=Temperature",
      "tag_name": "temperature",
      "direction": "read",
      "poll_interval": 0
    },
    {
      "node_id": "ns=2;s=Setpoint",
      "tag_name": "setpoint",
      "direction": "readwrite",
      "poll_interval": 10
    },
    {
      "node_id": "ns=2;s=ValveCommand",
      "tag_name": "valve_cmd",
      "direction": "write",
      "poll_interval": 0
    }
  ],
  "subscription_interval": 500,
  "poll_interval": 5,
  "reconnect_interval": 10,
  "max_reconnect_attempts": 0,
  "publish_to_channel": true,
  "channel_name": "opcua_data",
  "debug_enabled": false
}
```

<br/>

## Tags

This application exposes the following tags under the `opcua/` prefix:

### Status Tags

| Tag | Description |
|-----|-------------|
| **opcua/status** | Current connection state (`initializing`, `disconnected`, `connecting`, `connected`, `reconnecting`, `error`) |
| **opcua/last_loop** | ISO 8601 timestamp of the last main loop iteration |
| **opcua/connected_at** | ISO 8601 timestamp of when the connection was established |
| **opcua/error** | Last error message, or `null` when no error is present |

### Data Tags (per mapped node)

For each configured node mapping with tag name `{tag_name}`:

| Tag | Description |
|-----|-------------|
| **opcua/{tag_name}** | Current value read from the OPC UA node |
| **opcua/{tag_name}_updated_at** | ISO 8601 timestamp of the last value update |

### Write Request Tags (for writable nodes)

For each node mapping with direction `write` or `readwrite`:

| Tag | Description |
|-----|-------------|
| **opcua/write_request_{tag_name}** | Set this tag to trigger a write to the OPC UA node (cleared after processing) |
| **opcua/write_status_{tag_name}** | Result of the last write operation (`success`, `requested_value`, `timestamp`) |

<br/>

## How It Works

1. **Initialisation** -- On startup, the application initialises the state machine in the `disconnected` state and immediately transitions to `connecting`.
2. **Connection** -- The OPC UA client connects to the configured server endpoint, applying security and authentication settings as configured. Once connected, it resolves all configured node mappings and sets up subscriptions for real-time monitoring or registers nodes for polling.
3. **Data Acquisition** -- Subscribed nodes push value changes to the application via the `SubscriptionHandler` callback. Polled nodes are read at their configured intervals during each main loop iteration. In both cases, updated values are written to the corresponding Doover tags.
4. **Write Handling** -- On each loop iteration, the application checks for pending write requests in `opcua/write_request_{tag_name}` tags. When found, it writes the value to the corresponding OPC UA node, clears the request tag, and updates a write status tag with the result.
5. **Channel Publishing** -- If enabled, all pending value changes (from both subscriptions and polling) are batched into a single JSON payload and published to the configured Doover data channel.
6. **Reconnection** -- If the connection is lost, the state machine transitions to `reconnecting` and attempts to re-establish the connection. After exceeding the maximum retry count (if configured), it transitions to `error` and waits for a timeout before resetting to `disconnected` to try again.

<br/>

## Integrations

This device app works with:

- **OPC UA Servers** -- Any OPC UA-compliant server (PLCs, SCADA systems, industrial gateways, simulation servers)
- **Doover Tag System** -- Exposes OPC UA data as Doover tags, making it available to all other apps on the device
- **Doover Data Channels** -- Optionally publishes batched value updates to a data channel for consumption by processors or integrations
- **Other Doover Apps** -- Any app on the same device can read OPC UA values from tags or trigger writes via write request tags

<br/>

## Need Help?

- Email: support@doover.com
- [Doover Documentation](https://docs.doover.com)
- [App Developer Documentation](https://github.com/getdoover/opcua-interface/blob/main/DEVELOPMENT.md)

<br/>

## Version History

### v0.1.0 (Current)
- Initial release
- OPC UA server connection with security and authentication support
- Subscription-based real-time node monitoring
- Configurable per-node polling
- Bidirectional read/write support via the Doover tag system
- Automatic reconnection with configurable retry limits
- Optional data channel publishing for bulk value updates
- Connection state machine with full lifecycle management

<br/>

## License

This app is licensed under the [Apache License 2.0](https://github.com/getdoover/opcua-interface/blob/main/LICENSE).
