"""SmartHome Butler - 设备发现脚本"""
import asyncio
import json
import logging
from pathlib import Path

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


async def discover_mqtt_devices(broker: str = "localhost", port: int = 1883):
    """通过 MQTT 发现设备"""
    logger.info(f"扫描 MQTT 设备 ({broker}:{port})...")
    try:
        import paho.mqtt.client as mqtt

        discovered = []

        def on_message(client, userdata, msg):
            try:
                payload = json.loads(msg.payload.decode("utf-8"))
                logger.info(f"发现: {msg.topic} -> {payload}")
                discovered.append({"topic": msg.topic, "payload": payload})
            except Exception:
                pass

        client = mqtt.Client()
        client.on_message = on_message
        client.connect(broker, port, 60)
        client.subscribe("home/+/+")
        client.subscribe("smarthome/discovery/#")

        # 等待 10 秒收集设备信息
        client.loop_start()
        await asyncio.sleep(10)
        client.loop_stop()
        client.disconnect()

        logger.info(f"发现 {len(discovered)} 个设备消息")
        return discovered
    except ImportError:
        logger.warning("paho-mqtt 未安装")
        return []


async def discover_network_devices():
    """通过 mDNS/Zeroconf 发现局域网设备"""
    logger.info("扫描局域网设备 (mDNS)...")
    try:
        from zeroconf import Zeroconf, ServiceBrowser

        devices = []

        class Listener:
            def add_service(self, zeroconf, service_type, name):
                info = zeroconf.get_service_info(service_type, name)
                if info:
                    devices.append({
                        "name": name,
                        "type": service_type,
                        "ip": ".".join(str(b) for b in info.addresses[0]) if info.addresses else "",
                        "port": info.port,
                    })

        zeroconf = Zeroconf()
        services = [
            "_http._tcp.local.",
            "_hue._tcp.local.",
            "_miio._udp.local.",
            "_ewelink._tcp.local.",
        ]
        browser = ServiceBrowser(zeroconf, services, Listener())
        await asyncio.sleep(5)
        zeroconf.close()

        logger.info(f"发现 {len(devices)} 个网络设备")
        return devices
    except ImportError:
        logger.warning("zeroconf 未安装")
        return []


async def scan_xiaomi_gateway(ip: str = "192.168.1.255"):
    """扫描小米网关"""
    logger.info(f"扫描小米网关 ({ip})...")
    try:
        from miio import Discovery
        devices = Discovery.discover_mdns()
        logger.info(f"发现 {len(devices)} 个小米设备")
        return [{"ip": d.ip, "token": d.token, "model": d.model} for d in devices]
    except ImportError:
        logger.warning("python-miio 未安装")
        return []


async def generate_device_config(discovered: list):
    """将发现的设备生成配置文件"""
    config_path = Path("config/devices.yaml")
    devices = []

    for i, d in enumerate(discovered):
        devices.append({
            "id": f"device_{i:03d}",
            "name": d.get("name", f"设备_{i}"),
            "type": "other",
            "room": "",
            "integration": "mqtt",
            "capabilities": [],
        })

    config = {"devices": devices}

    import yaml
    with open(config_path, "w", encoding="utf-8") as f:
        yaml.dump(config, f, allow_unicode=True, default_flow_style=False)

    logger.info(f"已生成设备配置: {config_path} ({len(devices)} 个设备)")


async def main():
    """运行设备发现"""
    logger.info("🔍 SmartHome Butler 设备发现")
    logger.info("=" * 40)

    all_devices = []

    # MQTT 发现
    mqtt_devices = await discover_mqtt_devices()
    all_devices.extend(mqtt_devices)

    # 网络发现
    net_devices = await discover_network_devices()
    all_devices.extend(net_devices)

    if all_devices:
        await generate_device_config(all_devices)
    else:
        logger.info("未发现设备，已生成示例配置")
        await generate_device_config([
            {"name": "客厅灯", "type": "light"},
            {"name": "卧室灯", "type": "light"},
            {"name": "客厅空调", "type": "air_conditioner"},
            {"name": "温湿度传感器", "type": "sensor"},
            {"name": "智能门锁", "type": "lock"},
        ])


if __name__ == "__main__":
    asyncio.run(main())
