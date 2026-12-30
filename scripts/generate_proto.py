"""Run from the repository root after installing grpcio-tools==1.86.1."""
from pathlib import Path
import subprocess
import sys

import grpc_tools

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "rpc"
subprocess.run(
    [
        sys.executable, "-m", "grpc_tools.protoc",
        f"-I{ROOT / 'services/progress-service/proto'}",
        f"-I{OUT}",
        f"-I{Path(grpc_tools.__file__).parent / '_proto'}",
        f"--python_out={OUT}", f"--grpc_python_out={OUT}",
        str(ROOT / "services/progress-service/proto/progress.proto"),
        str(OUT / "recallmind.proto"),
    ],
    check=True,
)
# protoc emits top-level imports; these bindings live in the shared rpc package.
for file in OUT.glob("*_pb2*.py"):
    source = file.read_text(encoding="utf-8")
    for module in ("progress_pb2", "recallmind_pb2"):
        source = source.replace(f"import {module} as ", f"from rpc import {module} as ")
    file.write_text(source, encoding="utf-8")
print("Generated Python gRPC bindings in rpc/")

# Keep the existing progress client's import path working with the same schema.
legacy = ROOT / "services/progress-service/proto"
for name in ("progress_pb2.py", "progress_pb2_grpc.py"):
    source = (OUT / name).read_text(encoding="utf-8")
    source = source.replace("from rpc import progress_pb2 as ", "from proto import progress_pb2 as ")
    (legacy / name).write_text(source, encoding="utf-8")
