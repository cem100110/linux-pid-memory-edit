# Linux memory editor via PID
## WARNING! Program is translated from Turkish to English. So expect unexpected keybindings.
Allows you to edit, corrupt or delete memory parts of a process.
### How it works:
Linux allows to edit a memory of a process via /proc/PID/mem. But not all parts of memory are writable and neither of them are both executable and writable so you cannot inject executable code. The parts that not writable aren't listed.
### More simple code is here
```python
pid = input("PID:").strip()
print(f"sudo cat /proc/{pid}/maps")
input("Press enter to continue...")
sp = input("Start point (HEX):").strip()
ep = input("Stop point (HEX):").strip()
spd = int(sp, 16)
epd = int(ep, 16)
diff = epd - spd
ifput = input("What to copy (file destination):").strip()
print(f"sudo dd if={ifput} of=/proc/{pid}/mem seek={str(spd)} bs=1 count={str(diff)} conv=notrunc")
```
