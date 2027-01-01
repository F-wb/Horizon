"""horizon-webhook 测试入口包装：注入钉钉加签后调用上游 CLI。"""

import sys

sys.path.insert(0, "/app")

from dingtalk import install as install_dingtalk  # noqa: E402
from provider_chain import install as install_provider_chain  # noqa: E402

install_dingtalk()
install_provider_chain()

from src.services.webhook_cli import main  # noqa: E402

if __name__ == "__main__":
    sys.argv[0] = "horizon-webhook"
    main()
