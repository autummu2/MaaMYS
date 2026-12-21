import sys
from pathlib import Path

# 嵌入式 Python 以隔离模式运行，脚本所在目录不会自动加入 sys.path
_SCRIPT_DIR = str(Path(__file__).resolve().parent)
if _SCRIPT_DIR not in sys.path:
    sys.path.insert(0, _SCRIPT_DIR)

from maa.agent.agent_server import AgentServer
from maa.toolkit import Toolkit

import enter_channel
import my_action
import my_reco


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    Toolkit.init_option("./")

    if len(sys.argv) < 2:
        print("Usage: python main.py <socket_id>")
        print("socket_id is provided by AgentIdentifier.")
        sys.exit(1)
        
    socket_id = sys.argv[-1]

    AgentServer.start_up(socket_id)
    AgentServer.join()
    AgentServer.shut_down()


if __name__ == "__main__":
    main()
