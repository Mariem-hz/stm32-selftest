from host.link import SerialLink
from host.protocol import Cmd

link = SerialLink("COM3")
link.transact(Cmd.PWM_SET, bytes([0x03, 0xE8, 0x01, 0xF4]))   # 1000 Hz, 50 %
for i in range(5):
    r = link.transact(Cmd.PWM_MEASURE)
    value = (r.data[1] << 8) | r.data[2] if len(r.data) >= 3 else None
    print(i, "status", r.data[0], "value", value)
link.close()