
import base64
import json
import pickletools
import zlib

MAX_SIZE = 100 * 1024 * 1024

SAFE_OPS = {
    "PROTO", "FRAME", "STOP",
    "MEMOIZE", "BINPUT", "LONG_BINPUT",
    "SHORT_BINUNICODE", "BINUNICODE",
    "BINUNICODE8", "UNICODE",
    "SHORT_BINBYTES", "BINBYTES",
}


def load_hidden_cases(raw):
    # Some records already contain ordinary JSON.
    try:
        cases = json.loads(raw)
    except (ValueError, TypeError):
        # Otherwise, decode base64 and decompress.
        compressed = base64.b64decode(raw, validate=True)

        decompressor = zlib.decompressobj()
        data = decompressor.decompress(
            compressed, MAX_SIZE + 1
        )

        if len(data) > MAX_SIZE or not decompressor.eof:
            raise ValueError(
                "Private test data exceeds size limit "
                "or is incomplete"
            )

        # Inspect pickle opcodes instead of using
        # unsafe pickle.loads().
        strings = []
        for opcode, argument, _ in pickletools.genops(data):
            if opcode.name not in SAFE_OPS:
                raise ValueError(
                    f"Unsupported pickle opcode: {opcode.name}"
                )

            if opcode.name in {
                "SHORT_BINUNICODE", "BINUNICODE",
                "BINUNICODE8", "UNICODE",
                "SHORT_BINBYTES", "BINBYTES",
            }:
                strings.append(argument)

        if len(strings) != 1:
            raise ValueError(
                "Unexpected serialized private-test format"
            )

        payload = strings[0]
        if isinstance(payload, bytes):
            payload = payload.decode("utf-8")

        cases = json.loads(payload)

    if not isinstance(cases, list):
        raise ValueError("Expected a list of test cases")

    for case in cases:
        if not isinstance(case, dict):
            raise ValueError("Invalid test case")

        if not all(k in case for k in (
            "input", "output", "testtype"
        )):
            raise ValueError("Missing test-case fields")

        if case["testtype"] != "stdin":
            raise ValueError(
                "Only stdin-based problems are supported"
            )

    return cases
