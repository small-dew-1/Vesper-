import os
import sys
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path

from vesper.providers.base import ProviderError
from vesper.storage.paths import data_dir


def codex_disabled() -> Path:
    return data_dir() / "codex.disabled"


def _vault():
    # Only use native stores. Never accept a third-party plaintext fallback.
    if sys.platform == "win32":
        from keyring.backends.Windows import WinVaultKeyring

        return WinVaultKeyring()
    if sys.platform == "darwin":
        from keyring.backends.macOS import Keyring
    else:
        from keyring.backends.SecretService import Keyring
    return Keyring()


def validate_key(value: str) -> str:
    key = value.strip()
    if not key or not key.isascii() or not key.isprintable() or " " in key:
        raise ProviderError("API Key 为空或包含无效字符。")
    return key


@dataclass(frozen=True)
class ApiEndpoint:
    name: str
    url: str
    variable: str

    @property
    def service(self) -> str:
        # Separate profiles, even for the same OS user. Changing the URL requires a new key.
        profile = os.path.normcase(str(data_dir().resolve()))
        scope = sha256(f"{profile}|{self.url}".encode()).hexdigest()[:24]
        return f"Vesper/{self.name}/{scope}"

    def from_env(self) -> bool:
        return bool(os.getenv(self.variable, "").strip())

    def saved(self) -> str | None:
        try:
            return _vault().get_password(self.service, self.name)
        except Exception:  # noqa: BLE001 - native vault errors may include secrets
            raise ProviderError(f"无法访问系统密钥库，可设置 {self.variable}。") from None

    def key(self) -> str:
        value = os.environ[self.variable] if self.from_env() else self.saved()
        if not value:
            raise ProviderError(f"请先执行 vesper connect {self.name} 或设置 {self.variable}。")
        return validate_key(value)

    def save(self, value: str) -> None:
        key = validate_key(value)
        try:
            _vault().set_password(self.service, self.name, key)
        except Exception:  # noqa: BLE001 - native vault errors may include secrets
            raise ProviderError(f"系统密钥库写入失败，可设置 {self.variable}。") from None

    def forget(self) -> None:
        if self.saved() is not None:
            try:
                _vault().delete_password(self.service, self.name)
            except Exception:  # noqa: BLE001 - native vault errors may include secrets
                raise ProviderError("系统密钥库删除失败。") from None


DEEPSEEK = ApiEndpoint("deepseek", "https://api.deepseek.com", "DEEPSEEK_API_KEY")
OPENAI = ApiEndpoint("openai", "https://api.openai.com/v1", "OPENAI_API_KEY")
API_ENDPOINTS = {endpoint.name: endpoint for endpoint in (DEEPSEEK, OPENAI)}


def deepseek_key() -> str:
    return DEEPSEEK.key()
