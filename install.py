"""Install the Codex skill for the current user. No network access or browser changes."""
import argparse
import os
from pathlib import Path
import shutil
import tempfile

SRC = Path(__file__).resolve().parent
NAME = "cnki-fusion"
START = "<!-- cnki-fusion:begin -->"
END = "<!-- cnki-fusion:end -->"
FILES = ("SKILL.md", "README.md", "agents/openai.yaml", "agents/route.md",
         "evals/capability-contract.json",
         "references/archive.md", "references/chrome.md", "references/export.md",
         "references/merge.md", "references/research.md", "references/tools.md",
         "scripts/archive.py", "scripts/cnki_fields.py", "scripts/export.py",
         "scripts/merge.py", "scripts/records.py")


def instructions(config):
    for filename in ("AGENTS.override.md", "AGENTS.md"):
        path = config / filename
        if path.is_symlink():
            raise ValueError(f"请手动检查链接配置文件 {path}")
        if path.exists() and path.read_bytes().strip():
            return path
    return config / "AGENTS.md"


def update(raw, remove=False):
    """Keep all bytes outside the marked block, including BOM and CRLF."""
    text = raw.decode("utf-8")
    line = "\r\n" if "\r\n" in text else "\n"
    prefix = line if text and not text.endswith("\n") else ""
    if START in text or END in text:
        if text.count(START) != 1 or text.count(END) != 1 or text.index(START) > text.index(END):
            raise ValueError("已有规则标记不完整，未改写配置")
        before, after = text.split(START)[0], text.split(END)[1]
        if after.startswith(line):
            after = after[len(line):]
    elif remove:
        return raw
    else:
        before, after = text + prefix, ""
    if remove:
        return (before + after).encode("utf-8")
    rule = (SRC / "agents/route.md").read_text(encoding="utf-8").strip().replace("\n", line)
    return (before + START + line + rule + line + END + line + after).encode("utf-8")


def same_skill(dest):
    return all((dest / f).is_file() and (dest / f).read_bytes() == (SRC / f).read_bytes() for f in FILES)


def replace_rules(path, old, new):
    if old == new:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=path.parent) as directory:
        temp = Path(directory) / path.name
        temp.write_bytes(new)
        if path.is_symlink() or (path.read_bytes() if path.exists() else b"") != old:
            raise ValueError("配置已发生变化，请重试")
        if path.exists():
            shutil.copymode(path, temp)
        else:
            temp.chmod(0o600)
        os.replace(temp, path)


def run(action, home, config):
    base = home / ".agents"
    dest = base / "skills" / NAME
    rules = instructions(config)
    raw = rules.read_bytes() if rules.exists() else b""
    if dest.is_symlink() or (dest.exists() and not dest.is_dir()):
        raise ValueError(f"请先核对同名链接或文件 {dest}")
    if dest.exists():
        manifest = dest / "SKILL.md"
        if not manifest.is_file() or "name: cnki-fusion" not in manifest.read_text(encoding="utf-8").splitlines():
            raise ValueError(f"不替换无法识别的同名目录 {dest}")
    if action == "disable" and dest.exists() and not same_skill(dest):
        raise ValueError("安装的文件与本包不同，请检查并备份后手动停用")
    new = update(raw, remove=action == "disable")
    if (config / "skills" / NAME / "SKILL.md").exists():
        print("注意：旧目录也包含同名 Skill，未变动，请检查客户端是否重复显示。")
    if action == "check":
        skill_ok = same_skill(dest)
        rules_ok = raw == new
        print(f"技能文件 {'一致' if skill_ok else '缺失或不同'}  {dest}")
        print(f"路由规则 {'一致' if rules_ok else '缺失或不同'}  {rules}")
        print("本检查不访问浏览器，也不测试知网登录。")
        return 0 if skill_ok and rules_ok else 1
    change = dest.exists() if action == "disable" else not same_skill(dest)
    if not change and new == raw:
        print("已处于目标状态，无需更改。")
        return 0
    if SRC == dest.resolve() and change:
        raise ValueError("请从解压到其他位置的安装包运行")
    backups = base / "cnki-fusion-backups"
    backups.mkdir(parents=True, exist_ok=True)
    backup = Path(tempfile.mkdtemp(prefix="backup-", dir=backups))
    print("备份目录", backup)
    if new != raw and rules.exists():
        shutil.copy2(rules, backup / rules.name)
    previous = backup / NAME
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=base) as directory:
        staged = Path(directory) / NAME
        if change and action == "install":
            for f in FILES:
                (staged / f).parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(SRC / f, staged / f)
        if change and dest.exists():
            dest.rename(previous)
        moved = False
        try:
            if change and action == "install":
                staged.rename(dest)
                moved = True
            replace_rules(rules, raw, new)
        except (OSError, ValueError, KeyboardInterrupt):
            if moved:
                dest.rename(staged)
            if previous.exists():
                previous.rename(dest)
            raise
    print("已停用" if action == "disable" else "已安装", dest)
    print("规则文件", rules)
    print("请在本机 Codex 新会话中验证。")
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    for key, hint in (("install", "安装或升级并启用文献任务路由"), ("check", "仅检查文件和规则"),
                      ("disable", "将技能移入备份并移除本包规则")):
        group.add_argument("--" + key, dest="action", action="store_const", const=key, help=hint)
    args = parser.parse_args()
    try:
        home = Path.home()
        config = Path(os.environ.get("CODEX_HOME") or home / ".codex").expanduser()
        if not config.is_absolute():
            raise ValueError("CODEX_HOME 应为绝对路径")
        raise SystemExit(run(args.action, home, config))
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
