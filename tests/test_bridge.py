from unittest.mock import Mock
from smoothorbit.bridge import snapshot,payload,commit,seconds
api=Mock()
event=dict(id="foo",etag="v1",summary="demo",start={"dateTime":"2026-12-30T07:00:00Z"},end={"dateTime":"2026-12-30T08:00:00Z"})
api.list.return_value.execute.side_effect=[dict(nextPageToken="a"),dict(items=[event,dict(status="cancelled")])]
row,=snapshot(api)
assert row["start"]%86400==45000 and row["end"]-row["start"]==3600
body=payload("Moved","2026-12-31","2027-01-01")
assert seconds(body["end"])-seconds(body["start"])==86400
for action,data in [("patch",body),("delete",None)]:
    req=getattr(api,action).return_value
    req.headers={}
    commit(api,row,data)
    assert req.headers=={"If-Match":"v1"}
    req.execute.assert_called_once()
commit(api,dict(new_id="abc123"),body)
assert api.insert.call_args.kwargs["body"]["id"]=="abc123"
try: payload("Invalid","2027-01-01","2026-12-31")
except ValueError: pass
else: raise AssertionError
print("Offline calendar checks passed")
