import asyncio
import logging
import math
import random
import time

from asyncua import Server, ua

log = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)

NAMESPACE = "http://doover.com/opcua-simulator"


async def run_server():
    """Run a local OPC UA server that exposes sample nodes for testing."""
    server = Server()
    await server.init()
    server.set_endpoint("opc.tcp://0.0.0.0:4840/doover/simulator")
    server.set_server_name("Doover OPC UA Simulator")

    # Register namespace
    idx = await server.register_namespace(NAMESPACE)

    # Create a folder for our simulated objects
    objects = server.nodes.objects
    device_folder = await objects.add_folder(idx, "SimulatedDevice")

    # Add simulated variables
    temperature = await device_folder.add_variable(
        ua.NodeId("Temperature", idx), "Temperature", 25.0
    )
    await temperature.set_writable()

    humidity = await device_folder.add_variable(
        ua.NodeId("Humidity", idx), "Humidity", 50.0
    )
    await humidity.set_writable()

    pressure = await device_folder.add_variable(
        ua.NodeId("Pressure", idx), "Pressure", 1013.25
    )
    await pressure.set_writable()

    motor_speed = await device_folder.add_variable(
        ua.NodeId("MotorSpeed", idx), "MotorSpeed", 0.0
    )
    await motor_speed.set_writable()

    valve_position = await device_folder.add_variable(
        ua.NodeId("ValvePosition", idx), "ValvePosition", 0.0
    )
    await valve_position.set_writable()

    device_status = await device_folder.add_variable(
        ua.NodeId("DeviceStatus", idx), "DeviceStatus", "idle"
    )
    await device_status.set_writable()

    counter = await device_folder.add_variable(
        ua.NodeId("Counter", idx), "Counter", ua.Variant(0, ua.VariantType.Int32)
    )

    log.info(f"OPC UA Simulator server starting on opc.tcp://0.0.0.0:4840/doover/simulator")
    log.info(f"Namespace index: {idx}")
    log.info(f"Nodes created:")
    log.info(f"  Temperature: ns={idx};s=Temperature")
    log.info(f"  Humidity: ns={idx};s=Humidity")
    log.info(f"  Pressure: ns={idx};s=Pressure")
    log.info(f"  MotorSpeed: ns={idx};s=MotorSpeed")
    log.info(f"  ValvePosition: ns={idx};s=ValvePosition")
    log.info(f"  DeviceStatus: ns={idx};s=DeviceStatus")
    log.info(f"  Counter: ns={idx};s=Counter")

    async with server:
        count = 0
        while True:
            await asyncio.sleep(2)
            count += 1

            # Simulate varying sensor values
            t = time.time()
            new_temp = 25.0 + 5.0 * math.sin(t / 30.0) + random.uniform(-0.5, 0.5)
            new_humidity = 50.0 + 10.0 * math.sin(t / 60.0) + random.uniform(-1.0, 1.0)
            new_pressure = 1013.25 + 2.0 * math.sin(t / 120.0) + random.uniform(-0.1, 0.1)

            await temperature.write_value(round(new_temp, 2))
            await humidity.write_value(round(new_humidity, 2))
            await pressure.write_value(round(new_pressure, 2))
            await counter.write_value(ua.Variant(count, ua.VariantType.Int32))

            if count % 10 == 0:
                log.info(
                    f"Sim update #{count}: temp={new_temp:.1f}, "
                    f"humidity={new_humidity:.1f}, pressure={new_pressure:.1f}"
                )


if __name__ == "__main__":
    asyncio.run(run_server())
