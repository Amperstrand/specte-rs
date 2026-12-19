import io
def run(data):
    stream = io.BytesIO(data)
    d = stream.read(240)
    return "Can't find matching app for this request:\n\n %r" % stream.read(100)
cases = [
    b"", b"hello", b"backup", b"sign cHNidP8B", b"x"*240, b"x"*239,
    b"x"*240 + b"0123456789abcdef"*7,
    b"it's" + b"x"*236,
    b"x"*240 + b"it's rest",
    b"x"*239 + "é".encode() + b"zzzzz",
    b"x"*240 + b"a\nb",
    b"x"*240 + b"a\\b" + b"'c\"d",
    b"x"*240 + bytes(range(0, 40)),
    b"y"*240 + b"z"*100 + b"w"*60,
    b"x"*240 + b"z"*99 + "é".encode() + b"q",
    b"x"*240 + b"\xff\xfe\x80\xa0\x7f\x00\x09",
    b"x"*240 + b"a\rb\tc",
    b"x"*240 + b"\xc2\xa0\xe2\x80\x83",
]
for c in cases:
    print(run(c))
