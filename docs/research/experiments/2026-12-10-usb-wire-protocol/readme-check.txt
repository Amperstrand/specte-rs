# The commands of the section "The wire of Specter-DIY on a port" of rust/board/README.md, run as written, inside a network namespace, 2026-12-10T19:06:36Z
# (cargo host-run with --usb=127.0.0.1:8789 fed to its main menu with the test mnemonic; D=$(mktemp -d) && export D; the socat line; the Python snippet, with the legacy's own client and the tree of the legacy in place of its placeholder)

--- the README's Python snippet through the pseudo-terminal:
73c5da0a
--- the pseudo-terminal, in its temporary directory:
lrwxrwxrwx 1 ubuntu ubuntu 10 Dec 10 20:06 /tmp/tmp.87JttHq7Nm/specter-usb -> /dev/pts/9
--- the loopback's plain lines:
specte-device loopback: a device that is all console; console up
--- the request of the wire on the console's log:
"event":"host","result":"73c5da0a","seq":6}

# socat's log:
2026/12/10 20:06:47 socat[2475595] N PTY is /dev/pts/9
2026/12/10 20:06:47 socat[2475595] N opening connection to AF=2 127.0.0.1:8789
2026/12/10 20:06:47 socat[2475595] N successfully connected from local address AF=2 127.0.0.1:43278
2026/12/10 20:06:47 socat[2475595] N starting data transfer loop with FDs [5,5] and [7,7]
2026/12/10 20:06:48 socat[2475595] N write(7, 0x5e8359e57000, 17) completed
2026/12/10 20:06:48 socat[2475595] N write(5, 0x5e8359e57000, 5) completed
2026/12/10 20:06:48 socat[2475595] N write(5, 0x5e8359e57000, 8) completed
