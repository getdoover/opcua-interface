from pydoover.docker import run_app

from .application import OpcuaInterfaceApplication
from .app_config import OpcuaInterfaceConfig

def main():
    """
    Run the application.
    """
    run_app(OpcuaInterfaceApplication(config=OpcuaInterfaceConfig()))
