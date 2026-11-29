"""A stand-in ``docker`` for worker tests: records its argv, behaves per the last argument."""
import json
import os
import sys
import time

args = sys.argv[1:]
with open(os.environ["FAKE_DOCKER_LOG"], "a", encoding="utf-8") as log:
    log.write(json.dumps(args) + "\n")
if args[:1] == ["info"]:
    sys.exit(0)
if args[:1] == ["ps"]:
    print("secret-host-detail")
    sys.exit(0)
if args[:1] == ["inspect"] and "--type" in args:
    name = args[-1]
    if name in os.environ.get("FAKE_DOCKER_LABELLED", "").split(","):
        print("1" if "--format" in args else "{}")
        sys.exit(0)
    if name in os.environ.get("FAKE_DOCKER_FOREIGN", "").split(","):
        print("" if "--format" in args else "{}")
        sys.exit(0)
    sys.exit(1)
if args[:2] == ["image", "inspect"]:
    print('["gnucobol-ocesql:latest"] []')
    sys.exit(0)
if args[:1] in (["rm"], ["stop"]):
    sys.exit(0)
if args[:1] == ["run"]:
    mode = args[-1]
    if mode == "echo-stdin":
        sys.stdout.buffer.write(sys.stdin.buffer.read())
    elif mode == "write-result":
        spec = next(a for a in args if a.endswith(":/w"))
        with open(os.path.join(spec.split(":")[0], "result.txt"), "w") as handle:
            handle.write("from the sandbox")
    elif mode == "exit7":
        sys.stderr.buffer.write(b"boom\n")
        sys.stderr.flush()
        sys.exit(7)
    elif mode == "sleep":
        time.sleep(30)
    elif mode == "flood":
        sys.stdout.buffer.write(b"x" * 200_000)
        sys.stdout.flush()
        time.sleep(5)
    else:
        print("ran")
    sys.exit(0)
sys.exit(2)
