import curses
import os
import shutil
import subprocess

print("Program is translated from Turkish to English. Expect non-standard keybindings.")
RESET = "\033[0m"
BOLD = "\033[1m"
CYAN = "\033[96m"
GREEN = "\033[92m"
YELLOW = "\033[93m"
RED = "\033[91m"
MAGENTA = "\033[95m"
DIM = "\033[2m"


def banner() -> None:
    width = min(shutil.get_terminal_size((72, 20)).columns, 72)
    line = "=" * width
    print(f"\n{MAGENTA}{BOLD}{line}{RESET}")
    print(f"{CYAN}{BOLD}   MEM OFFSET & DD RUNNER   {DIM}|  AUTO MAPS  |  FAST BS  |  CURSES{RESET}")
    print(f"{MAGENTA}{BOLD}{line}{RESET}\n")


def parse_writable_regions(pid: str) -> list[dict]:
    maps_path = f"/proc/{pid}/maps"
    regions: list[dict] = []

    with open(maps_path, "r", encoding="utf-8", errors="replace") as f:
        for line in f:
            parts = line.strip().split(maxsplit=5)
            if len(parts) < 2:
                continue
            addr_range, perms = parts[0], parts[1]
            if "w" not in perms:
                continue
            if "-" not in addr_range:
                continue
            start_hex, end_hex = addr_range.split("-", 1)
            try:
                start_dec = int(start_hex, 16)
                end_dec = int(end_hex, 16)
            except ValueError:
                continue

            size = end_dec - start_dec
            if size <= 0:
                continue

            pathname = parts[5] if len(parts) == 6 else "[anon]"
            regions.append(
                {
                    "start_hex": start_hex,
                    "end_hex": end_hex,
                    "start_dec": start_dec,
                    "end_dec": end_dec,
                    "size": size,
                    "perms": perms,
                    "path": pathname,
                }
            )

    return regions


def pick_region_curses(pid: str, regions: list[dict]) -> dict | None:
    def _ui(stdscr) -> dict | None:
        curses.curs_set(0)
        stdscr.keypad(True)
        curses.start_color()
        curses.use_default_colors()
        curses.init_pair(1, curses.COLOR_CYAN, -1)
        curses.init_pair(2, curses.COLOR_BLACK, curses.COLOR_CYAN)
        curses.init_pair(3, curses.COLOR_GREEN, -1)
        curses.init_pair(4, curses.COLOR_YELLOW, -1)

        idx = 0
        scroll = 0

        while True:
            stdscr.erase()
            height, width = stdscr.getmaxyx()

            header = f" PID {pid} - Writable (rw) Parts ({len(regions)} many) | [Up/Down] Pick | [Enter] Choose | [q] Quit "
            stdscr.addnstr(0, 0, header[: max(0, width - 1)], width - 1, curses.color_pair(1) | curses.A_BOLD)

            list_top = 2
            list_height = max(1, height - list_top - 2)

            if idx < scroll:
                scroll = idx
            elif idx >= scroll + list_height:
                scroll = idx - list_height + 1

            for row_offset in range(list_height):
                item_idx = scroll + row_offset
                if item_idx >= len(regions):
                    break
                r = regions[item_idx]
                kb = r["size"] / 1024
                line_str = (
                    f"{r['start_hex']}-{r['end_hex']} "
                    f"[{r['perms']}] "
                    f"{r['size']}B ({kb:.1f}KiB) "
                    f"{r['path']}"
                )
                attr = curses.color_pair(2) | curses.A_BOLD if item_idx == idx else curses.color_pair(3)
                stdscr.addnstr(list_top + row_offset, 0, line_str, width - 1, attr)

            sel = regions[idx]
            footer = f" Selected: 0x{sel['start_hex']} -> 0x{sel['end_hex']} | Size: {sel['size']} bytes"
            stdscr.addnstr(height - 1, 0, footer, width - 1, curses.color_pair(4))

            stdscr.refresh()
            key = stdscr.getch()

            if key == curses.KEY_UP:
                idx = (idx - 1) % len(regions)
            elif key == curses.KEY_DOWN:
                idx = (idx + 1) % len(regions)
            elif key in (10, 13, curses.KEY_ENTER):
                return regions[idx]
            elif key in (ord("q"), ord("Q"), 27):
                return None

    return curses.wrapper(_ui)


def run_dd_part(ifput: str, pid: str, seek_bytes: int, bs: int, count: int) -> int:
    if count <= 0:
        return 0
    cmd_args = [
        "sudo",
        "dd",
        f"if={ifput}",
        f"of=/proc/{pid}/mem",
        f"seek={seek_bytes}B",
        f"bs={bs}",
        f"count={count}",
        "conv=notrunc",
    ]
    print(f"  {DIM}$ {' '.join(cmd_args)}{RESET}")
    res = subprocess.run(cmd_args, check=False)
    return res.returncode


def write_optimized(ifput: str, pid: str, start_dec: int, total_bytes: int) -> bool:
    block_size = 4096
    full_blocks = total_bytes // block_size
    rem_bytes = total_bytes % block_size

    try:
        if full_blocks > 0:
            rc = run_dd_part(ifput, pid, start_dec, block_size, full_blocks)
            if rc != 0:
                print(f"\n{RED}{BOLD}[HATA]{RESET} Write of (bs={block_size}) blocks were unsuccessful, Exit Code: {rc}")
                return False

        if rem_bytes > 0:
            rem_seek = start_dec + (full_blocks * block_size)
            rc = run_dd_part(ifput, pid, rem_seek, 1, rem_bytes)
            if rc != 0:
                print(f"\n{RED}{BOLD}[HATA]{RESET} Small byte writing (bs=1) unsuccessful, exit code: {rc}")
                return False

        return True
    except FileNotFoundError:
        print(f"\n{RED}{BOLD}[HATA]{RESET} sudo or dd is not installed..")
        return False
    except KeyboardInterrupt:
        print(f"\n{YELLOW}[!] Interrupted.{RESET}")
        return False


def ask_continue() -> bool:
    while True:
        choice = input(f"\n{CYAN}{BOLD}[?]{RESET} Want to continue? ({GREEN}d{RESET}=continue / {RED}c{RESET}=exit): ").strip().lower()
        if choice in ("d", "continue", "y", "yes", "e", "evet"):
            return True
        if choice in ("c", "quit", "qu,t", "q", "quit", "h", "no", "no"):
            return False
        print(f"{RED}  [!] Please 'd' (continue) or 'c' (quit).{RESET}")


def main() -> None:
    banner()

    while True:
        pid = input(f"{CYAN}{BOLD}[PID]{RESET} PID: ").strip()
        if pid.isdigit() and int(pid) > 0:
            break
        print(f"{RED}  [!] PID must be a positive integer.{RESET}")

    ifput = input(f"{CYAN}{BOLD}[SRC]{RESET} Resource or device path (example /dev/urandom): ").strip()
    if not ifput:
        print(f"{RED}  [!] Needs a resource.{RESET}")
        return

    if not os.path.exists(ifput):
        print(f"{RED}  [!] No such file, directory or device: {ifput}{RESET}")
        return

    while True:
        try:
            regions = parse_writable_regions(pid)
        except PermissionError:
            print(f"{RED}{BOLD}[HATA]{RESET} /proc/{pid}/maps is unreadable (permission denied).")
            return
        except FileNotFoundError:
            print(f"{RED}{BOLD}[HATA]{RESET} /proc/{pid}/maps is not there. Maybe the process died.")
            return

        if not regions:
            print(f"{YELLOW}[!] The process does not have any writable parts.{RESET}")
            return

        selected = pick_region_curses(pid, regions)
        if selected is None:
            print(f"\n{YELLOW}[!] Choice interrupted, exiting...{RESET}")
            break

        spd = selected["start_dec"]
        epd = selected["end_dec"]
        diff = selected["size"]
        pages = diff / 4096

        print(f"\n{MAGENTA}{'-' * 72}{RESET}")
        print(f"  {BOLD}PID:{RESET}        {CYAN}{pid}{RESET}")
        print(f"  {BOLD}Resource:{RESET}     {CYAN}{ifput}{RESET}")
        print(f"  {BOLD}Region:{RESET}      {GREEN}0x{selected['start_hex']}{RESET} - {GREEN}0x{selected['end_hex']}{RESET} ({selected['perms']})")
        print(f"  {BOLD}Start (DEC):{RESET} {GREEN}{spd}{RESET}")
        print(f"  {BOLD}Size (Byte):{RESET}{YELLOW}{BOLD} {diff} {RESET}{DIM}(~{pages:.2f} pages){RESET}")
        print(f"  {BOLD}Tag:{RESET}     {DIM}{selected['path']}{RESET}")
        print(f"{MAGENTA}{'-' * 72}{RESET}\n")

        print(f"{GREEN}{BOLD}Optimized writing starting...{RESET}")
        ok = write_optimized(ifput, pid, spd, diff)
        if ok:
            print(f"\n{GREEN}{BOLD}[TAMAM]{RESET} {diff} bytes of data successfully wrote.")

        if not ask_continue():
            print(f"\n{CYAN}Exited.{RESET}")
            break


if __name__ == "__main__":
    main()
