"""Fake API-shaped data for OFFLINE tests only. Never used for real analysis."""
import random

PHASES = [["PHASE2"], ["PHASE3"], ["PHASE2", "PHASE3"], ["PHASE1", "PHASE2"], ["NA"], []]
STATUSES = ["COMPLETED", "TERMINATED", "RECRUITING", "WITHDRAWN", "SUSPENDED",
            "UNKNOWN", "ACTIVE_NOT_RECRUITING", "NOT_YET_RECRUITING"]
CONDS = [["Breast Cancer"], ["Type 2 Diabetes Mellitus"], ["Asthma"], ["COVID-19"],
         ["Rheumatoid Arthritis"], ["Major Depressive Disorder"], ["Heart Failure"],
         ["Healthy Volunteers"], ["Alzheimer's Disease", "Dementia"], ["Xyzzy Syndrome"]]
REASONS = ["Slow enrollment", "Lack of funding", "Sponsor decision", "Adverse events observed",
           "Futility at interim analysis", "PI left the institution", None]


def make_studies(n=300, seed=1, dup_every=50):
    rnd = random.Random(seed)
    out = []
    for i in range(n):
        nct = f"NCT{10000000 + i:08d}"
        status = rnd.choice(STATUSES)
        start_year = rnd.choice([2009, 2011, 2014, 2018, 2021])
        start = f"{start_year}-{rnd.randint(1,12):02d}" + ("" if rnd.random() < .5 else f"-{rnd.randint(1,28):02d}")
        pc = f"{start_year + rnd.randint(-1, 4)}-{rnd.randint(1,12):02d}-15" if rnd.random() < .8 else None
        comp = f"{start_year + rnd.randint(0, 25)}-06-30" if rnd.random() < .8 else None
        s = {"protocolSection": {
            "identificationModule": {"nctId": nct, "briefTitle": f"Study {i}"},
            "statusModule": {
                "overallStatus": status,
                "whyStopped": rnd.choice(REASONS) if status in ("TERMINATED", "WITHDRAWN", "SUSPENDED") else None,
                "startDateStruct": {"date": start, "type": "ACTUAL"},
                "primaryCompletionDateStruct": {"date": pc, "type": "ACTUAL"} if pc else None,
                "completionDateStruct": {"date": comp, "type": "ACTUAL"} if comp else None,
                "lastUpdatePostDateStruct": {"date": f"2025-{rnd.randint(1,12):02d}-{rnd.randint(1,28):02d}"}},
            "designModule": {"studyType": "INTERVENTIONAL", "phases": rnd.choice(PHASES),
                             "enrollmentInfo": {"count": rnd.randint(10, 800), "type": "ACTUAL"}},
            "conditionsModule": {"conditions": rnd.choice(CONDS)},
            "armsInterventionsModule": {"interventions": [{"type": "DRUG", "name": "x"}]},
            "sponsorCollaboratorsModule": {"leadSponsor": {"name": "Acme", "class": "INDUSTRY"}},
            "contactsLocationsModule": {"locations": [
                {"facility": " Site A ", "city": "Boston", "country": "United States",
                 "geoPoint": {"lat": 42.3, "lon": -71.0}},
                {"facility": "Site B", "city": "Pune", "country": "India"}]},
        }, "hasResults": False}
        if rnd.random() < .4:
            started, completed = rnd.randint(20, 300), None
            completed = int(started * rnd.uniform(.5, 1.05))      # sometimes > started -> negative rate
            s["hasResults"] = True
            s["resultsSection"] = {"participantFlowModule": {"periods": [{"milestones": [
                {"type": "STARTED", "achievements": [{"numSubjects": str(started // 2)},
                                                     {"numSubjects": str(started - started // 2)}]},
                {"type": "COMPLETED", "achievements": [{"numSubjects": str(completed)}]}]}]}}
        out.append(s)
        if dup_every and i % dup_every == 0:                       # exact duplicate NCT ID, newer
            d = {**s, "protocolSection": {**s["protocolSection"], "statusModule": {
                **s["protocolSection"]["statusModule"],
                "lastUpdatePostDateStruct": {"date": "2026-01-01"}}}}
            out.append(d)
    return out


class FakeResponse:
    def __init__(self, payload, status=200):
        self._p, self.status_code = payload, status

    def json(self):
        return self._p

    def raise_for_status(self):
        if self.status_code >= 400:
            import requests
            raise requests.HTTPError(f"HTTP {self.status_code}", response=self)


class FakeSession:
    """Serves `studies` in pages and fails once with a 503 to test the retry."""
    def __init__(self, studies, fail_first=True):
        self.studies, self.calls, self.fail_first = studies, [], fail_first

    def get(self, url, params=None, timeout=None):
        self.calls.append(dict(params))
        if self.fail_first:
            self.fail_first = False
            return FakeResponse({}, 503)
        size = params["pageSize"]
        start = int(params.get("pageToken", 0))
        chunk = self.studies[start:start + size]
        payload = {"studies": chunk, "totalCount": len(self.studies)}
        if start + size < len(self.studies):
            payload["nextPageToken"] = str(start + size)
        return FakeResponse(payload)
