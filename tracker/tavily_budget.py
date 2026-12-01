"""Persistent monthly basic-search allowance shared by scheduled tracker tasks.
Reserve before each attempt, including failed requests. Scheduled workflow is serialized.
This is a local allowance, not a reading of the provider account balance.
"""
from datetime import datetime, timezone
from calendar import monthrange

HEADERS=["month_utc","reserved_requests"]
MONTH_CAP=600

def paced_cap(now):
    # Allow cumulative daily allocation; unused allowance carries forward.
    return MONTH_CAP * now.day // monthrange(now.year, now.month)[1]

class Budget:
    def __init__(self, sh, now=None):
        from .sheet import _get_or_create
        self.ws=_get_or_create(sh,"Tavily budget",HEADERS)
        rows=self.ws.get_all_values()
        if not rows or rows[0]!=HEADERS:
            raise ValueError("Tavily budget header mismatch")
        now = now or datetime.now(timezone.utc)
        self.month=now.strftime("%Y-%m")
        self.limit=paced_cap(now)
        matches=[(i,r) for i,r in enumerate(rows[1:],2) if r and r[0]==self.month]
        if len(matches)>1:
            raise ValueError("Duplicate budget month")
        if matches:
            self.row,r=matches[0]
            self.used=int(r[1])
            if self.used<0:
                raise ValueError("Negative budget count")
        else:
            self.ws.append_row([self.month,0],value_input_option="RAW")
            self.row=len(rows)+1
            self.used=0
    def reserve(self):
        if self.used>=self.limit:
            print(f"Tavily pacing: {self.used}/{self.limit} reserved this month; deferred", flush=True)
            return False
        self.ws.update([[self.used+1]],f"B{self.row}",value_input_option="RAW")
        self.used+=1
        return True
