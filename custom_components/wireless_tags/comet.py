"""One read-only SOAP wait. No server-supplied URLs or XML declarations of entities."""
import asyncio
import json
from xml.etree import ElementTree as ET

from . import adapter as a, client, session as api

OP = "GetNextUpdateForAllManagersOnDB2"
PATH = "/ethComet.asmx?op=" + OP
SOAP = "http://schemas.xmlsoap.org/soap/envelope/"
SERVICE = "http://mytaglist.com/ethComet"
NIL = "{http://www.w3.org/2001/XMLSchema-instance}nil"
TIMEOUT = 90


def parse(text):
    # UTF-8 only, bounded before parsing. No DTD, entity definitions or nested results.
    a.require("<!" not in text and "\x00" not in text)
    root = ET.fromstring(text)
    a.require(root.tag == f"{{{SOAP}}}Envelope" and len(root) == 1)
    body = root[0]
    a.require(body.tag == f"{{{SOAP}}}Body" and len(body) == 1)
    reply = body[0]
    a.require(reply.tag == f"{{{SERVICE}}}{OP}Response" and len(reply) == 1)
    result = reply[0]
    a.require(result.tag == f"{{{SERVICE}}}{OP}Result" and not len(result))
    if result.get(NIL) in ("1", "true"):
        a.require(not result.text)
        return []
    value = json.loads(result.text or "", object_pairs_hook=a.distinct,
                       parse_constant=a.reject_constant, parse_float=a.finite_float)
    # Manager availability and app alerts are not tag transitions.
    if value is None or (type(value) is dict and
                         ("alert" in value or all(type(v) is bool for v in value.values()))):
        return []
    a.require(type(value) is list and len(value) <= 1024)
    return value


async def wait(session, db):
    trace = api.Trace(op="comet", rule="database")
    token = api._PRIVATE.set(True)
    try:
        a.require(not session.closed and session.guard())
        session.check_limit(trace)
        client.positive(db)
        a.require(any(m.route == (a.ROOT, db) for m in session.scope[0].values()))
        content = (f'<s:Envelope xmlns:s="{SOAP}"><s:Body><{OP} xmlns="{SERVICE}">'
                   f'<dbid>{db}</dbid></{OP}></s:Body></s:Envelope>').encode()
        headers = {"Content-Type":"text/xml; charset=utf-8", "Accept":"text/xml",
                   "SOAPAction":f'"{SERVICE}/{OP}"'}
        url = a.ROOT + PATH
        trace.rule = "request_url"
        req = session.client.build_request("POST", url, content=content,
                                           headers=headers, timeout=TIMEOUT)
        a.require(str(req.url) == url and req.url.scheme == "https")
        trace.rule = "network"
        async with asyncio.timeout(TIMEOUT):
            response = await session.client.send(req, stream=True)
            try:
                trace.rule = "response_url"
                a.require(response.url == req.url and str(response.url) == url and not response.history)
                trace.status = status = response.status_code
                trace.rule = ("redirect" if 300 <= status < 400 else
                              "session_expired" if status == 401 else "body_format")
                if status == 429:
                    session.check_limit(trace, response)
                if status == 500:
                    trace.rule = await a.server_error(response)
                a.require(status == 200)
                return parse(await a.bounded(response, a.MAX_BYTES, ("text/xml", "application/xml")))
            finally:
                await response.aclose()
    except Exception as exc:
        failure = api.Failure(api.classify(trace, exc), trace)
    finally:
        api._PRIVATE.reset(token)
    raise failure
