#!/bin/bash
# x.sh: drive the virtual display :97 of ai-legion-small by hand, for the experiment with Sparrow.
#   x.sh shot NAME                 a screenshot into ~/specte-virt/e2e/shots/NAME.png
#   x.sh click X Y [NAME]          a click of the left button at X,Y of the display, then a screenshot
#   x.sh type "text" [NAME]        text typed as on a keyboard
#   x.sh key ctrl+l [NAME]         a combination of keys (xdotool syntax)
#   x.sh windows                   the windows that are visible
#   x.sh crop NAME X Y W H         a screenshot of one rectangle of the display
# The window of Sparrow was at 265,77 of 1070x770 on 2026-12-11: coordinates below are of the display.
set -u
export DISPLAY=:97
S="$HOME/specte-virt/e2e/shots"
mkdir -p "$S"
name() { echo "$S/${1:-$(date -u +%H%M%S)}.png"; }
case "$1" in
  shot)   import -window root "$(name "$2")" && echo "$(name "$2")" ;;
  click)  xdotool mousemove "$2" "$3" click 1; sleep "${5:-2}"; n=$(name "${4:-click-$2-$3}"); import -window root "$n" && echo "$n" ;;
  type)   shift; xdotool type --delay 40 "$1"; sleep "${3:-1}"; [ -n "${2:-}" ] && { import -window root "$(name "$2")" && echo "$(name "$2")"; } ;;
  key)    shift; k="$1"; sleep "${3:-2}"; [ -n "${2:-}" ] && { import -window root "$(name "$2")" && echo "$(name "$2")"; } ;;
  windows)
    for w in $(xdotool search --onlyvisible --name "." 2>/dev/null); do
      n=$(xdotool getwindowname "$w" 2>/dev/null); [ -n "$n" ] && echo "window $w: '$n' $(xdotool getwindowgeometry "$w" 2>/dev/null | tr '\n' ' ')"
    done | head -12 ;;
  crop)   import -window root -crop "$5x$6+$3+$4" "$(name "$2")" && echo "$(name "$2")" ;;
  *) echo "usage: x.sh shot|click|type|key|windows|crop ..." ;;
esac
