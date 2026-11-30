import time
from ttboard.demoboard import DemoBoard
from ttboard.mode import RPMode

OP_LDI = 0x4
OP_ADD = 0x5
OP_SUB = 0x6
OP_XOR = 0x7
OP_OR  = 0x8
OP_AND = 0x9
OP_SHL = 0xB
OP_JZ  = 0xD
OP_JNZ = 0xE
OP_EXT = 0xF

EXT_KIL    = 0x0
EXT_GWRITE = 0x4
GWRITE_GPIO_OUT = 0x2

SPI_WRITE     = 0x01
SPI_EXEC_ADDR = 0x04

PIN_CS_N = 1 << 0
PIN_SCK  = 1 << 1
PIN_MOSI = 1 << 2


class DfPuterDriver:
    def __init__(self, clk_hz=10):
        self.tt = DemoBoard.get()
        print("Using enabled design:", self.tt.shuttle.enabled)
        self.tt.mode = RPMode.ASIC_RP_CONTROL
        self.tt.uio_oe_pico.value = 0x00
        self.clk_hz = clk_hz
        self.reset_cpu()

    def _tick(self, n=1):
        for _ in range(n):
            self.tt.clock_project_once()

    def reset_cpu(self):
        self.tt.clock_project_stop()
        self.tt.ui_in.value = PIN_CS_N
        self.tt.reset_project(True)
        self._tick(10)
        self.tt.reset_project(False)
        self._tick(2)

    def _spi_begin(self):
        self.tt.clock_project_stop()
        self.tt.ui_in.value = 0x00
        self._tick(3)

    def _spi_end(self):
        self._tick(4)
        self.tt.ui_in.value = PIN_CS_N
        self._tick(3)

    def _spi_xfer_byte(self, tx_byte):
        rx_byte = 0
        for bit in range(7, -1, -1):
            mosi = PIN_MOSI if ((tx_byte >> bit) & 1) else 0
            self.tt.ui_in.value = mosi
            self._tick(2)
            self.tt.ui_in.value = mosi | PIN_SCK
            self._tick(3)
            miso = int(self.tt.uo_out.value) & 0x01
            rx_byte = (rx_byte << 1) | miso
            self.tt.ui_in.value = mosi
            self._tick(3)
        return rx_byte

    def spi_write(self, addr, data_bytes):
        self._spi_begin()
        self._spi_xfer_byte(SPI_WRITE)
        self._spi_xfer_byte(addr & 0xFF)
        for b in data_bytes:
            self._spi_xfer_byte(b & 0xFF)
        self._spi_end()

    def spi_exec(self, addr=0x00):
        self._spi_begin()
        self._spi_xfer_byte(SPI_EXEC_ADDR)
        self._spi_xfer_byte(addr & 0xFF)
        self._spi_end()


def insn(op, regdest, opt1, opt2):
    return [((op & 0xF) << 4) | (regdest & 0x7), ((opt1 & 0xF) << 4) | (opt2 & 0xF)]

def LDI(rd, imm8):       return [((OP_LDI & 0xF) << 4) | (rd & 0x7), imm8 & 0xFF]
def ADD(rd, rs1, rs2):   return insn(OP_ADD, rd, rs1, rs2)
def SUB(rd, rs1, rs2):   return insn(OP_SUB, rd, rs1, rs2)
def XOR(rd, rs1, rs2):   return insn(OP_XOR, rd, rs1, rs2)
def OR(rd, rs1, rs2):    return insn(OP_OR,  rd, rs1, rs2)
def AND(rd, rs1, rs2):   return insn(OP_AND, rd, rs1, rs2)
def SHL(rd, rs):         return insn(OP_SHL, rd, rs, 0)
def JZ(addr):            return [OP_JZ  << 4, addr & 0xFF]
def JNZ(addr):           return [OP_JNZ << 4, addr & 0xFF]
def GWRITE_OUT(rs):      return insn(OP_EXT, rs, EXT_GWRITE, GWRITE_GPIO_OUT)
def KIL():               return insn(OP_EXT, 0, EXT_KIL, 0)


prog = []
listing = []

def emit(bytes_list, text):
    addr = len(prog)
    prog.extend(bytes_list)
    listing.append((addr, bytes_list, text))

emit(LDI(0, 0x00), "LDI R0, 0x00    ; acc = 0")
emit(LDI(1, 0x01), "LDI R1, 0x01    ; const 1")
emit(LDI(2, 0x04), "LDI R2, 0x04    ; loop counter = 4")
emit(LDI(3, 0x5A), "LDI R3, 0x5A    ; mask = 0x5A")

loop_addr = len(prog)
emit(ADD(0, 0, 2),      "ADD R0, R0, R2  ; acc += counter")
emit(XOR(0, 0, 3),      "XOR R0, R0, R3  ; acc ^= 0x5A")
emit(GWRITE_OUT(0),     "GWRITE R0       ; show acc on uo_out LEDs")
emit(SUB(2, 2, 1),      "SUB R2, R2, R1  ; counter -= 1 (sets Z=1 at 0)")
emit(JNZ(loop_addr),    f"JNZ 0x{loop_addr:02X}        ; loop back if counter != 0")

after_jz_addr = len(prog) + 4  # skip over the 2-byte trap at 0x14
emit(JZ(after_jz_addr), f"JZ  0x{after_jz_addr:02X}        ; counter==0 (Z=1), skip trap")
emit(LDI(0, 0xEE),      "LDI R0, 0xEE    ; TRAP (skipped if JZ works!)")

emit(LDI(4, 0x0F),      "LDI R4, 0x0F    ; low-nibble mask")
emit(AND(0, 0, 4),      "AND R0, R0, R4  ; acc &= 0x0F")
emit(SHL(0, 0),         "SHL R0, R0      ; acc <<= 1")
emit(OR(0, 0, 1),       "OR  R0, R0, R1  ; acc |= 1")
emit(ADD(0, 0, 3),      "ADD R0, R0, R3  ; acc += 0x5A")
emit(GWRITE_OUT(0),     "GWRITE R0       ; output final result to LEDs")
emit(KIL(),             "KIL             ; halt CPU")

print(f"\n=== XOR + JUMP + ALU PROGRAM IN SRAM ({len(prog)} bytes) ===")
for addr, b, text in listing:
    print(f"  0x{addr:02X}: {b[0]:02X} {b[1]:02X}   {text}")

notes = {
    0x5E: "Loop #1: (0x00 + 4) ^ 0x5A = 0x5E  -> JNZ loops",
    0x3B: "Loop #2: (0x5E + 3) ^ 0x5A = 0x3B  -> JNZ loops",
    0x67: "Loop #3: (0x3B + 2) ^ 0x5A = 0x67  -> JNZ loops",
    0x32: "Loop #4: (0x67 + 1) ^ 0x5A = 0x32  -> R2=0 (Z=1), JZ skips trap",
    0x5F: "Final:   (((0x32 & 0x0F) << 1) | 1) + 0x5A = 0x5F  -> KIL",
    0xEE: "ERROR: JZ failed to skip trap!",
}

# ---- Upload & Execute @ 10 Hz ----
cpu = DfPuterDriver(clk_hz=10)
print("\nUploading over SPI & running CPU at 10 Hz...")
cpu.spi_write(0x00, prog)
cpu.spi_exec(0x00)

t0 = time.ticks_ms()
cpu.tt.clock_project_PWM(cpu.clk_hz)

print("\n  Time   | LEDs (uo_out) | Hex  | Dec | What the CPU just executed")
print("  -------+---------------+------+-----+------------------------------------------------------------")

last_val = 0
max_ms = int((160 / cpu.clk_hz) * 1000) + 4000 
while time.ticks_diff(time.ticks_ms(), t0) < max_ms:
    val = int(cpu.tt.uo_out.value)
    if val != last_val:
        elapsed = time.ticks_diff(time.ticks_ms(), t0) / 1000.0
        desc = notes.get(val, "unexpected value")
        print(f"  {elapsed:5.1f}s | {val:08b}      | 0x{val:02X} | {val:3d} | {desc}")
        last_val = val
        if val == 0x5F:
            time.sleep_ms(1000) 
            break
    time.sleep_ms(100)

cpu.tt.clock_project_stop()
final_val = int(cpu.tt.uo_out.value)
print(f"\nDone! Final uo_out = 0x{final_val:02X} ({final_val}), expected 0x5F (95)")
assert final_val == 0x5F