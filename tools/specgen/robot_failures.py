"""Per failed test of a Robot output.xml: the failing keyword, its args, the message.

  .venv/bin/python tools/specgen/robot_failures.py build/robot-legacy/output.xml spec/stories/generated.json

The second argument is the story file the suite was generated from: it names the failing step.
"""
import sys, json
import xml.etree.ElementTree as ET
root = ET.parse(sys.argv[1]).getroot()
stories = {s["id"]: s for s in json.load(open(sys.argv[2]))["stories"]}
for t in root.iter("test"):
    if t.find("status").get("status") == "PASS":
        continue
    body = [kw for kw in t.findall("kw")]
    ok_steps = 0
    for kw in body:
        st = kw.find("status")
        args = " ".join((v.text or "") for v in kw.findall("arg"))
        if st.get("status") == "PASS":
            if kw.get("name") != "Device Should Show":
                ok_steps += 1
            continue
        msg = " / ".join((m.text or "").strip().replace("\n"[:1], " ")[:400] for m in kw.iter("msg"))
        print(f"{t.get('name')} [{kw.get('name')} {args[:90]!r}] passed steps before: {ok_steps}")
        print(f"    {msg[:900]}")
        break
