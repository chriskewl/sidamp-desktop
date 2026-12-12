import numpy as np, subprocess
from pyresidfp import SoundInterfaceDevice
from pyresidfp._pyresidfp import ChipModel, SamplingMethod
from pyresidfp import WritableRegister as W

REGS = list(W)

def render(regs, cycles_per_tick, clock, model='6581', rate=44100):
    dev = SoundInterfaceDevice(model=ChipModel.MOS6581 if model == '6581' else ChipModel.MOS8580,
                               sampling_method=SamplingMethod.RESAMPLE, clock_frequency=clock, sampling_frequency=rate)
    sid = dev._sid
    out = []
    order = [r for r in range(25) if r not in (4, 11, 18)] + [4, 11, 18]
    for row in regs:
        for r in order:
            sid.write(REGS[r], int(row[r]))
        out.append(np.array(sid.clock(int(cycles_per_tick)), dtype=np.int16))
    return np.concatenate(out)

def save_mp3(samples, path, rate=44100):
    p = subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-f', 's16le', '-ar', str(rate), '-ac', '1', '-i', '-',
                        '-b:a', '160k', path], input=samples.tobytes())
    assert p.returncode == 0
