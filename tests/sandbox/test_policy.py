"""Sandbox worker policy: what an API (or an attacker holding its secret) may ask for."""

from __future__ import annotations

import pytest

from engine.execution.container_hardening import container_run_hardening_flags
from engine.sandbox.policy import (
    CONTAINER_USER,
    PolicyConfig,
    evaluate,
    parse_size,
)

ROOT = "/opt/systemaops/sandbox-staging"
CFG = PolicyConfig(staging_root=ROOT)
IMAGE = "gnucobol-ocesql:latest"
DIGEST_REF = "eclipse-temurin@sha256:" + "a" * 64
IMAGE_ID = "sha256:" + "b" * 64


def ev(args, **kw):
    kw.setdefault("realpath", lambda p: p)
    kw.setdefault("exists", lambda p: True)
    return evaluate(args, CFG, **kw)


def run_args(*extra, image=IMAGE, command=("sh", "-c", "true"), hardening=True):
    flags = container_run_hardening_flags("oracle") if hardening else []
    return ["run", "--rm", *flags, "--network", "none", *extra, image, *command]


def test_adapter_shaped_oracle_run_is_allowed_and_rebuilt():
    args = ["run", "--rm", "-i", "--init", *container_run_hardening_flags("oracle"),
            "--name", "oracle-1", "--network", "none", "--memory", "512m", "--cpus", "1.0",
            "--pids-limit", "256", "--workdir", "/workspace",
            "-v", f"{ROOT}/r1/ws:/workspace", "-v", f"{ROOT}/r1/src:/src:ro",
            IMAGE, "sh", "-c", "cobc -x main.cob"]
    d = ev(args)
    assert d.allowed, d.reason
    argv = list(d.argv)
    assert argv[:4] == ["docker", "run", "--pull", "never"]
    for pair in (["--network", "none"], ["--cap-drop", "ALL"], ["--user", CONTAINER_USER],
                 ["--security-opt", "no-new-privileges=true"], ["--label", "systemaops.sandbox=1"]):
        assert any(argv[i:i + 2] == pair for i in range(len(argv))), pair
    assert argv[-3:] == ["sh", "-c", "cobc -x main.cob"] and IMAGE in argv
    assert d.container_name == "oracle-1"


def test_probe_run_without_limits_gets_default_ceilings():
    d = ev(["run", "--rm", "--network", "none", IMAGE, "cobc", "--version"])
    assert d.allowed
    argv = list(d.argv)
    assert argv[argv.index("--memory") + 1] == CFG.default_memory
    assert argv[argv.index("--pids-limit") + 1] == CFG.default_pids
    assert d.container_name and d.container_name.startswith("sbx-")


def test_maven_shaped_run_with_tmpfs_and_env_is_allowed():
    d = ev(run_args("--workdir", "/workspace/project", "-e", "HOME=/tmp", "-e", "MAVEN_CONFIG=/tmp/.m2",
                    "-v", f"{ROOT}/p:/workspace/project",
                    "--tmpfs", "/workspace/project/target:rw,exec,size=512m,mode=1777",
                    image="maven-offline-springboot:latest"))
    assert d.allowed, d.reason


@pytest.mark.parametrize("image", [IMAGE, DIGEST_REF, "opensourcecobol/opensourcecobol4j:2.1.0", "ocesql-pg:latest"])
def test_allowlisted_image_forms(image):
    assert ev(run_args(image=image)).allowed


def test_image_id_needs_an_allowlisted_repo():
    assert ev(run_args(image=IMAGE_ID), repos_of_id=lambda r: ["gnucobol-ocesql"]).allowed
    assert not ev(run_args(image=IMAGE_ID), repos_of_id=lambda r: ["alpine"]).allowed
    assert not ev(run_args(image=IMAGE_ID)).allowed  # unknown to the daemon: fail closed


@pytest.mark.parametrize("args", [
    ["run", "--privileged", "x"],
    ["run", "--network", "host", IMAGE],
    ["run", "--network", "bridge", IMAGE],
    ["run", "--user", "0", IMAGE],
    ["run", "--user", "root", IMAGE],
    ["run", "--cap-add", "SYS_ADMIN", IMAGE],
    ["run", "--cap-drop", "NET_RAW", IMAGE],
    ["run", "--security-opt", "seccomp=unconfined", IMAGE],
    ["run", "--security-opt", "apparmor=unconfined", IMAGE],
    ["run", "--pid", "host", IMAGE],
    ["run", "--ipc", "host", IMAGE],
    ["run", "--device", "/dev/sda", IMAGE],
    ["run", "--volumes-from", "other", IMAGE],
    ["run", "--mount", "type=bind,src=/,dst=/h", IMAGE],
    ["run", "--entrypoint", "sh", IMAGE],
    ["run", "--pull", "always", IMAGE],
    ["run", "--label", "systemaops.sandbox=1", IMAGE],
    ["run", "--env-file", "/etc/passwd", IMAGE],
    ["run", "--userns", "host", IMAGE],
    ["run", "--cgroup-parent", "x", IMAGE],
    ["run", "--dns", "1.1.1.1", IMAGE],
    ["run", "--publish", "80:80", IMAGE],
    ["run", "-p", "80:80", IMAGE],
    ["run", "-d", IMAGE],
    ["run", "--memory", "64g", IMAGE],
    ["run", "--memory", "lots", IMAGE],
    ["run", "--memory", "512m", "--memory", "256m", IMAGE],
    ["run", "--cpus", "64", IMAGE],
    ["run", "--pids-limit", "-1", IMAGE],
    ["run", "--pids-limit", "100000", IMAGE],
    ["run", "--ulimit", "nofile=1:1", IMAGE],
    ["run", "--ulimit", f"fsize={10**12}", IMAGE],
    ["run", "--name", "bad name; rm", IMAGE],
    ["run", "--name", "../x", IMAGE],
    ["run", "--workdir", "relative", IMAGE],
    ["run"],
    ["run", "--rm"],
    ["run", "--memory"],
])
def test_dangerous_or_unknown_run_is_refused(args):
    assert not ev(args).allowed


@pytest.mark.parametrize("image", ["alpine", "ubuntu:22.04", "sh", "evil.io/gnucobol-ocesql:latest",
                                   "GNUCOBOL-OCESQL", "gnucobol-ocesql:latest;id", "-it", "gnucobol-ocesql-evil"])
def test_non_allowlisted_image_is_refused(image):
    assert not ev(["run", "--network", "none", image]).allowed


@pytest.mark.parametrize("spec", [
    "/:/host",
    "/etc:/etc:ro",
    "/var/run/docker.sock:/var/run/docker.sock",
    f"{ROOT}:/w",                       # the whole staging root exposes other runs
    f"{ROOT}/../etc:/w",
    f"{ROOT}/a/../../etc:/w",
    f"{ROOT}x/a:/w",                    # prefix lookalike
    f"{ROOT}/a/:/w",                    # not normalised
    f"{ROOT}//a:/w",
    f"{ROOT}/a:/proc",
    f"{ROOT}/a:/proc/sys",
    f"{ROOT}/a:/var/run",
    f"{ROOT}/a:w",                      # relative destination
    f"{ROOT}/a:/w:z",                   # unknown mode
    f"{ROOT}/a:/w:ro:extra",
    "named-volume:/w",
    "relative/path:/w",
    f"{ROOT}/a",
])
def test_mount_outside_staging_or_malformed_is_refused(spec):
    assert not ev(run_args("-v", spec)).allowed


def test_mount_through_a_symlink_or_missing_source_is_refused():
    spec = f"{ROOT}/run1/link:/w"
    assert not ev(run_args("-v", spec), realpath=lambda p: "/etc").allowed
    assert not ev(run_args("-v", spec), exists=lambda p: False).allowed
    assert ev(run_args("-v", spec)).allowed


def test_too_many_mounts_refused():
    mounts = [x for i in range(CFG.max_mounts + 1) for x in ("-v", f"{ROOT}/m{i}:/m{i}")]
    assert not ev(run_args(*mounts)).allowed


@pytest.mark.parametrize("spec", ["/t:rw,suid", "/t:dev", "/t:size=99g", "relative:rw", "/proc/x:rw", "/t:mode=bad"])
def test_bad_tmpfs_is_refused(spec):
    assert not ev(run_args("--tmpfs", spec)).allowed


@pytest.mark.parametrize("env", ["LD_PRELOAD=/x.so", "DOCKER_HOST=tcp://x", "JAVA_TOOL_OPTIONS=-javaagent:x",
                                 "HOME", "1BAD=1", "A B=1", "BASH_ENV=/x"])
def test_bad_environment_is_refused(env):
    assert not ev(run_args("-e", env)).allowed


def test_flag_like_words_after_the_image_are_the_command_not_flags():
    d = ev(run_args(command=("sh", "-c", "id", "--privileged", "-v", "/:/host")))
    assert d.allowed
    assert list(d.argv)[-6:] == ["sh", "-c", "id", "--privileged", "-v", "/:/host"]
    assert d.argv.index(IMAGE) < d.argv.index("--privileged")
    # Nothing before the image mounts the host root.
    assert "/:/host" not in d.argv[: d.argv.index(IMAGE)]


def test_equals_form_flags_are_checked_too():
    assert not ev(["run", "--network=host", IMAGE]).allowed
    assert ev(["run", "--network=none", "--memory=256m", IMAGE]).allowed


@pytest.mark.parametrize("args", [
    ["build", "."], ["pull", "alpine"], ["exec", "c", "sh"], ["cp", "c:/x", "/y"], ["commit", "c"],
    ["network", "ls"], ["volume", "ls"], ["system", "prune"], ["images"], ["login"], ["save", IMAGE],
    ["load"], ["tag", IMAGE, "x"], ["kill", "c"], ["attach", "c"], ["--host", "tcp://x", "info"],
    ["-H", "tcp://x", "ps"], ["info", "--format", "{{json .}}"], ["ps", "-a"], [], [""],
    ["rm", "c"], ["rm", "-f", "a", "b"], ["rm", "-f", "../x"], ["rm", "-fv", "c"],
    ["stop", "c"], ["stop", "--time", "9999", "c"], ["stop", "--time", "5", "a", "b"],
    ["inspect"], ["inspect", "a", "b"], ["inspect", "--format", "{{json .}}", IMAGE],
    ["image", "ls"], ["image", "inspect"], ["image", "inspect", "alpine"],
    ["image", "inspect", IMAGE, "--format", "{{json .Config.Env}}"],
])
def test_other_docker_commands_are_unreachable(args):
    assert not ev(args).allowed


@pytest.mark.parametrize("args,kind", [
    (["info"], "probe"), (["ps"], "probe"),
    (["image", "inspect", IMAGE], "image-inspect"),
    (["image", "inspect", IMAGE, "--format", "{{.Id}}"], "image-inspect"),
    (["inspect", "--format", "{{index .RepoDigests 0}}", IMAGE], "image-inspect"),
])
def test_probe_and_image_inspection_are_allowed(args, kind):
    d = ev(args)
    assert d.allowed and d.kind == kind


def test_container_verbs_force_the_container_type_and_need_a_label_check():
    for args, expect in ((["stop", "--time", "5", "oracle-1"], ["docker", "stop", "--time", "5", "oracle-1"]),
                         (["rm", "-f", "oracle-1"], ["docker", "rm", "-f", "oracle-1"]),
                         (["inspect", "oracle-1"], ["docker", "inspect", "--type", "container", "oracle-1"])):
        d = ev(args)
        assert d.allowed and d.needs_label_check and list(d.argv) == expect


def test_oversized_or_nul_command_is_refused():
    assert not ev(run_args(command=("sh", "-c", "x" * (600 * 1024)))).allowed
    assert not ev(run_args(command=("sh", "-c", "a\x00b"))).allowed
    assert not ev(["run", 5]).allowed  # type: ignore[list-item]


@pytest.mark.parametrize("text,expected", [("512m", 512 * 1024**2), ("1g", 1024**3), ("2G", 2 * 1024**3),
                                           ("100", 100), ("-1", None), ("1.5g", None), ("", None), ("5x", None)])
def test_parse_size(text, expected):
    assert parse_size(text) == expected
