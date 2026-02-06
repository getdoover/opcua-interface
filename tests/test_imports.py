"""
Basic tests for an application.

This ensures all modules are importable and that the config is valid.
"""

def test_import_app():
    from opcua_interface.application import OpcuaInterfaceApplication
    assert OpcuaInterfaceApplication

def test_config():
    from opcua_interface.app_config import OpcuaInterfaceConfig

    config = OpcuaInterfaceConfig()
    assert isinstance(config.to_dict(), dict)

def test_ui():
    from opcua_interface.app_ui import OpcuaInterfaceUI
    assert OpcuaInterfaceUI

def test_state():
    from opcua_interface.app_state import OpcuaInterfaceState
    assert OpcuaInterfaceState