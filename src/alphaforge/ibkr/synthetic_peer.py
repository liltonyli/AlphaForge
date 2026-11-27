"""In-memory SDK peer for offline verification."""

from threading import Condition


class FakeSocket:
    """Scripted peer, not a socket subclass; full outbound bytes drive replies.

    Independent frame parsing checks the wire, rather than trusting operation
    names supplied by the adapter. No server or listening socket is created.
    """

    def __init__(
        self,
        version=200,
        *,
        account="DU1234567",
        reply=None,
        short=7,
        handshake=None,
        preloaded=b"",
        fragment=17,
    ):
        self.version, self.account, self.reply = version, account, reply
        self.short, self.fragment = short, fragment
        self.handshake = handshake
        self.preloaded = preloaded
        self.received = bytearray()
        self.inbound = bytearray()
        self.frames = []
        self.condition = Condition()
        self.closed = False
        self.timeout = 0.05
        self.endpoint = None
        self.fail_close = False

    @staticmethod
    def framed(body):
        return len(body).to_bytes(4, "big") + body

    def classic(self, code, *fields):
        payload = b"".join(str(field).encode() + b"\0" for field in fields)
        code = code.to_bytes(4, "big") if self.version >= 201 else str(code).encode() + b"\0"
        return self.framed(code + payload)

    def settimeout(self, timeout):
        assert 0 < timeout <= 2.0
        self.timeout = timeout

    def connect(self, endpoint):
        self.endpoint = endpoint

    def push(self, data):
        with self.condition:
            self.inbound.extend(data)
            self.condition.notify_all()

    def send(self, data):
        if self.short == 0:
            return 0
        with self.condition:
            n = min(self.short, len(data))
            self.received.extend(data[:n])
            if not self.frames:
                if len(self.received) < 8:
                    return n
                assert self.received[:4] == b"API\0"
                size = int.from_bytes(self.received[4:8], "big")
                if len(self.received) < size + 8:
                    return n
                hello = bytes(self.received[: size + 8])
                assert hello == b"API\0" + self.framed(b"v100..226")
                del self.received[: size + 8]
                self.frames.append(("hello", hello))
                body = (
                    self.handshake
                    if self.handshake is not None
                    else (str(self.version).encode() + b"\0Synthetic UTC\0")
                )
                self.push(self.framed(body) + self.preloaded)
            while len(self.received) >= 4:
                size = int.from_bytes(self.received[:4], "big")
                if len(self.received) < size + 4:
                    break
                frame = bytes(self.received[4 : size + 4])
                del self.received[: size + 4]
                if self.version >= 201:
                    code, payload = int.from_bytes(frame[:4], "big"), frame[4:]
                else:
                    code, payload = frame.split(b"\0", 1)
                    code = int(code)
                self.frames.append((code, payload))
                response = self.reply(self, code) if self.reply else self.default_reply(code)
                if response:
                    self.push(response)
            return n

    def default_reply(self, code):
        if code in {71, 271}:
            return self.classic(9, 1, 300) + self.classic(15, 1, self.account)
        if code in {62, 262}:
            return self.classic(
                63, 1, 41, self.account, "NetLiquidation", "2000.125", "USD"
            ) + self.classic(64, 1, 41)
        if code in {61, 261}:
            return self.classic(
                61,
                3,
                self.account,
                756733,
                "SPY",
                "STK",
                "",
                0,
                "",
                "",
                "SMART",
                "USD",
                "SPY",
                "SPY",
                "1.25",
                "410.125",
            ) + self.classic(62, 1)
        if code in {16, 216}:
            return self.classic(53, 1)  # Explicitly synthetic empty API-order set.
        assert code in {63, 64, 263, 264}, f"Forbidden outbound ID {code}"
        return b""

    def open_order(self):
        """Independent server-200 STK/LMT fixture; zeros are synthetic values.

        Field groups follow the inspected classic OpenOrder protocol, rather
        than generating a fixture by running the implementation under test.
        """
        assert self.version == 200
        groups = [
            [12],  # Order ID; container-capable server has no version field.
            [756733, "SPY", "STK", "", 0, "", "", "SMART", "USD", "SPY", "SPY"],
            ["BUY", "3", "LMT", 410.125, 0, "DAY", "", self.account, "O", 0, "", 5, 998877],
            [0, 0, 0, "", ""],  # Outside RTH, hidden, discretionary, after, shares allocation.
            ["", "", "", "", ""],  # FA group/method/percentage, model, good-till.
            ["", 0, "", 0, "", -1, 0],  # Rule80A, offset, settling, short sale, auction.
            [0, 0, 0, 0, 0, 0],  # Box, stock range, display.
            [0, 0, 0, 0, 0, 0, 0, 0, 0, 0],  # Block through trigger method.
            [0, 0, "", 0, 0, 0],  # Volatility; no delta-neutral order.
            [0, 0, 0, 0],  # Trail and basis points.
            ["", 0, 0, 0],  # Combo description/counts, smart routing count.
            [0, 0, 0, "", 0, "", "", 0, 0, "", 0],  # Scale, hedge, clearing, algo, solicited.
            [0, "Submitted"],  # whatIf=false, order state.
            ["", "", "", "", "", "", "", "", ""],  # Before/change/after margin strings.
            [0, 0, 0, "USD"],  # Fees and currency.
            ["USD", 0, 0, 0, 0, 0, 0, 0, 0, 0, "3", "", 0],  # Outside RTH preview; no allocations.
            [""],  # Warning.
            [0, 0, 0],  # Randomize size/price, conditions count.
            ["", 0, 0, 0, 0, 0, 0, 0],  # Adjusted order fields.
            ["", "", "", 0],  # Soft-dollar tier and cash quantity.
            [0, 0, 0, 0, 0, 0, 0],  # Hedge/OMS/discretionary/price algo/duration/ATS/parent.
            [0, 0, 0, 0, 0],  # Peg-best/peg-mid attributes.
            ["", 0, "", 0, "", 0, "", 0],  # Customer through CME, submitter, imbalance.
        ]
        return self.classic(5, *(value for group in groups for value in group))

    def recv(self, size):
        with self.condition:
            if not self.inbound and not self.closed:
                self.condition.wait(timeout=min(self.timeout, 0.01))
            if self.closed:
                return b""
            if not self.inbound:
                raise TimeoutError("Synthetic peer idle")
            n = min(size, self.fragment, len(self.inbound))
            result = bytes(self.inbound[:n])
            del self.inbound[:n]
            return result

    def close(self):
        with self.condition:
            if self.fail_close:
                raise OSError("Synthetic close failure")
            self.closed = True
            self.condition.notify_all()

    def fileno(self):
        return -1 if self.closed else 123456
