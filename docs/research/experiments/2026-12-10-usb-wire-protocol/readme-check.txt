# The commands of the section "The wire of Specter-DIY on a port" of rust/board/README.md, run as written, inside a network namespace, 2026-12-10T17:13:57Z
# (cargo host-run with --usb=127.0.0.1:8789, a driver feeding the console to the main menu with the test mnemonic, socat, and the Python snippet with the legacy's own client)

--- the README's Python snippet through the pseudo-terminal:
73c5da0a
--- the pseudo-terminal:
lrwxrwxrwx 1 ubuntu ubuntu 11 Dec 10 18:14 /tmp/specter-usb -> /dev/pts/10
--- the loopback's plain lines:
specte-device loopback: a device that is all console; console up
--- the request of the wire on the console's log:
"event":"host","result":"73c5da0a","seq":6}

# socat's log:
2026/12/10 18:14:08 socat[2306009] N PTY is /dev/pts/10
2026/12/10 18:14:08 socat[2306009] N opening connection to AF=2 127.0.0.1:8789
2026/12/10 18:14:08 socat[2306009] N successfully connected from local address AF=2 127.0.0.1:34298
2026/12/10 18:14:08 socat[2306009] N starting data transfer loop with FDs [5,5] and [7,7]
2026/12/10 18:14:09 socat[2306009] N write(7, 0x5c94767b3000, 17) completed
2026/12/10 18:14:09 socat[2306009] N write(5, 0x5c94767b3000, 5) completed
2026/12/10 18:14:09 socat[2306009] N write(5, 0x5c94767b3000, 10) completed

# the console's log of the loopback, the lines of the wire's request and its answer:
"event":"host","result":"73c5da0a","seq":6}
