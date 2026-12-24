# Copyright (C) 2026 Tim Michals
# SPDX-License-Identifier: GPL-3.0-or-later
"""The real FPGA behind a Cubie A7Z: PC -> ssh -> Linux (RPMsg) -> E902 (fpga_link_app) -> Dual-SPI."""
import base64
import os
import select
import subprocess
import time

from .design import load_design
from .host import FpgaHost
from .tlp import MEM_RD, SIZE, Tlp

# Runs on the A7Z: TLPs from stdin to the E902's "abstractx-tlp" endpoint, its answers to stdout.
RELAY = r'''
import fcntl, glob, os, select, struct, subprocess, sys, time
NAME = "abstractx-tlp"
def node():
    for d in glob.glob("/sys/class/rpmsg/rpmsg[0-9]*"):
        try:
            if open(d + "/name").read().strip() == NAME: return "/dev/" + os.path.basename(d)
        except OSError: pass
if not glob.glob("/dev/rpmsg_ctrl*"): subprocess.call(["modprobe", "rpmsg_ctrl"])
end = time.monotonic() + 3
while not node() and time.monotonic() < end:
    ctrl = glob.glob("/dev/rpmsg_ctrl*")
    if ctrl:
        fd = os.open(ctrl[0], os.O_RDWR)
        fcntl.ioctl(fd, (1 << 30) | (40 << 16) | (0xB5 << 8) | 1, struct.pack("<32sII", NAME.encode(), 1024, 1024))
        os.close(fd)
    time.sleep(0.1)
if not node(): sys.exit("no RPMsg endpoint: is fpga_link_app running?")
dev = os.open(node(), os.O_RDWR)
os.write(dev, b"helo")
os.write(1, b"READY\n")
buf = b""
while True:
    for fd in select.select([0, dev], [], [])[0]:
        if fd == dev:
            m = os.read(dev, 512)
            if m and len(m) % 64 == 0: os.write(1, m)
        else:
            d = os.read(0, 4096)
            if not d: sys.exit(0)
            buf += d
            while len(buf) >= 64:
                os.write(dev, buf[:64]); buf = buf[64:]
'''


# @impl [SPEC-FAB-13] docs/SPECIFICATION.md
class BoardTransport:
    """The CRC and the SPI commands are the E902's; here a TLP is just 64 bytes."""
    name = "board"
    WINDOW = 4          # packets sent before waiting for the FPGA: the queue in the E902 is short and drops the rest
    # @rule LINK-8
    FENCE_TAG = 0xFE    # of the read that is waited for
    FENCE_ADDR = 0x40000000

    def __init__(self, ssh):
        code = base64.b64encode(RELAY.encode()).decode()
        cmd = f"python3 -u -c 'import base64;exec(base64.b64decode(\"{code}\"))'"
        self.p = subprocess.Popen([*ssh, cmd], stdin=subprocess.PIPE, stdout=subprocess.PIPE, bufsize=0)
        self.buf = b""
        self.sent = 0
        line = b""
        while not line.endswith(b"\n"):
            if not select.select([self.p.stdout], [], [], 20)[0]:
                raise TimeoutError("the A7Z relay did not start")
            c = self.p.stdout.read(1)
            if not c:
                raise ConnectionError("the A7Z relay ended")
            line += c
        if line != b"READY\n":
            raise ConnectionError(line.decode(errors="replace"))
        self.s = self       # FpgaHost steps a simulator's clock; here a step waits up to 1 ms

    def step(self, _n=1):
        if select.select([self.p.stdout], [], [], 0.001)[0]:
            d = os.read(self.p.stdout.fileno(), 65536)
            if not d:
                raise ConnectionError("the A7Z relay ended")
            self.buf += d

    def write(self, tlp):
        self.p.stdin.write(tlp)
        self.sent += 1
        if self.sent >= self.WINDOW:
            self._fence()

    def _fence(self):
        self.p.stdin.write(Tlp(MEM_RD, addr=self.FENCE_ADDR, tag=self.FENCE_TAG).pack())
        end = time.monotonic() + 2
        while time.monotonic() < end:
            for at in range(0, len(self.buf) - SIZE + 1, SIZE):
                if Tlp.unpack(self.buf[at:at + SIZE]).tag == self.FENCE_TAG:
                    self.buf = self.buf[:at] + self.buf[at + SIZE:]
                    self.sent = 0
                    return
            self.step()
        raise TimeoutError("the FPGA does not answer")

    def pending(self):
        return len(self.buf) >= SIZE

    def read(self):
        if not self.pending():
            return None
        frame, self.buf = self.buf[:SIZE], self.buf[SIZE:]
        return frame

    def close(self):
        self.p.stdin.close()
        self.p.wait(5)


def connect(ssh, design="tang_nano20k_link"):
    """ssh: the command and its options, e.g. ["ssh", "root@a7z"]."""
    host = FpgaHost(BoardTransport(ssh))
    host.design = load_design(design)
    return host
