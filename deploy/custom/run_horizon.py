"""Horizon 主程序包装入口：注入钉钉加签与备用模型跳过逻辑。"""

import sys

sys.path.insert(0, "/app")

from dingtalk import install as install_dingtalk  # noqa: E402
from provider_chain import install as install_provider_chain  # noqa: E402

install_dingtalk()
install_provider_chain()

from src.main import main  # noqa: E402

if __name__ == "__main__":
    sys.argv[0] = "horizon"
    main()
