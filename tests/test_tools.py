import pytest

from vesper.tools.base import ToolCall, ToolError
from vesper.tools.executor import PermissionPolicy, ToolExecutor
from vesper.tools.registry import CurrentTime, ToolRegistry
from vesper.tools.sandbox import BaseSandbox


@pytest.mark.parametrize("args", ["null", "[1]", '{"extra":"x"}', "{bad"])
async def test_reject_invalid_arguments(args):
    executor = ToolExecutor(ToolRegistry(CurrentTime()), PermissionPolicy((CurrentTime.name,)))
    with pytest.raises(ToolError):
        await executor.execute(ToolCall("a", CurrentTime.name, args))


async def test_tool_allowlist_and_duplicate_names():
    registry = ToolRegistry(CurrentTime())
    with pytest.raises(ValueError):
        registry.register(CurrentTime())
    executor = ToolExecutor(registry, PermissionPolicy())
    assert not executor.schemas()
    with pytest.raises(ToolError, match="无权"):
        await executor.execute(ToolCall("x", CurrentTime.name, "{}"))


async def test_no_command_without_permission_and_sandbox():
    class Stub(BaseSandbox):
        async def execute(self, argv):
            return "mock"

    with pytest.raises(ToolError, match="权限"):
        await ToolExecutor(ToolRegistry(), PermissionPolicy(), sandbox=Stub()).run_command(
            ("test",)
        )
    policy = PermissionPolicy(commands=True)
    with pytest.raises(ToolError, match="沙箱"):
        await ToolExecutor(ToolRegistry(), policy).run_command(("test",))
    assert (
        await ToolExecutor(ToolRegistry(), policy, sandbox=Stub()).run_command(("test",)) == "mock"
    )
