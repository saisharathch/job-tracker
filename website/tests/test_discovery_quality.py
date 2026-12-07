"""Phase 14: offline matching and exact requisition evidence regression tests."""
import os
import unittest
from dataclasses import replace
from datetime import date, datetime, timezone, timedelta
from unittest.mock import patch

from tracker import enrich, main, matcher, top_matches
from tracker.adapters import Job
from tracker.discovery_audit import build as audit_build
from tracker.skills import skill_match, tokens


class MatchingTests(unittest.TestCase):
    def test_resume_aliases_common_to_both_views(self):
        stack = "JavaScript, JS, Node.js, SQL/DB, Go, React, Python*"
        resume = "js,nodejs,postgres,Golang,ReactJS"
        score, matched, missing = skill_match(stack, tokens(resume))
        self.assertEqual((score, missing), (100, set()))
        self.assertEqual(len(matched), 5)
        with patch.dict(os.environ, {"RESUME_SKILLS": resume}):
            self.assertEqual(enrich.resume_match(stack), (100, ""))
        self.assertEqual(top_matches.skill_match(stack, tokens(resume))[0], score)

    def test_missing_evidence_and_distinct_languages(self):
        self.assertEqual(skill_match("Java, JavaScript", {"js"})[0], 50)
        self.assertEqual(skill_match("Python*", {"python"})[0], None)
        self.assertEqual(skill_match("Python", set()), (None,set(),set()))
        with patch.dict(os.environ, {"RESUME_SKILLS": ""}):
            self.assertEqual(enrich.resume_match("Java"), ("", ""))

    def test_preferred_sections_do_not_mask_later_requirements(self):
        data = matcher.match_jd("Preferred qualifications: React\nRequired skills: Java, Python")
        self.assertIn("React*", data["hits"])
        self.assertIn("Java", data["hits"])
        self.assertIn("Python", data["hits"])
        self.assertEqual(data["strong"], 2)
        self.assertEqual(data["cats"], {"backend"})
        self.assertIn("React*", matcher.match_jd("Required Java. Nice to have React")["hits"])

    def test_roles_accept_common_spelling(self):
        today = date(2026,12,1)
        row = {"job_key":"x","company":"Example","title":"Engineer","posted_date":today.isoformat(),
               "status":"Active","tech_stack":"React","role_type":"Full-stack"}
        self.assertEqual(top_matches.rank(row,today,{"react"},roles={"full stack engineer"})[0],100)


class RequisitionTests(unittest.TestCase):
    def setUp(self):
        self.today = datetime.now(timezone.utc).date()
        self.job = Job("greenhouse","example","Example","r1","Software Engineer","Austin, TX, US",
                       "Engineering","",self.today.isoformat(),"https://example.com/r1",
                       "Build Python and Java applications.",False)

    def test_same_key_keeps_richer_description_and_earliest_date(self):
        older = (self.today-timedelta(days=4)).isoformat()
        complete = replace(self.job,description="Build Python and Java applications with React and TypeScript.")
        partial = replace(self.job,description="Build Python.",posted=older)
        a, _ = main.match_all([complete,partial,partial])
        b, _ = main.match_all([partial,complete])
        self.assertEqual(a,b)
        self.assertEqual(len(a),1)
        self.assertIn("React",a[self.job.key]["tech_stack"])
        self.assertEqual(a[self.job.key]["posted_date"],older)
        audit,_ = audit_build([{"company":"Example","ats_type":"greenhouse"}],
                              [complete,partial,partial],a,{},set(),[],"today",self.today)
        self.assertEqual(audit[0][4:7],[1,2,1])

    def test_distinct_requisitions_same_title_are_preserved(self):
        second = replace(self.job,id="r2",url="https://example.com/r2")
        result,_ = main.match_all([self.job,second])
        self.assertEqual(set(result),{self.job.key,second.key})

    def test_explicit_exclusion_across_duplicate_copies(self):
        blocked = replace(self.job,description="Build Python. Visa sponsorship is not available.")
        for observations in ([blocked,self.job],[self.job,blocked]):
            rejected,audit = {},{}
            result,counts = main.match_all(observations,rejected,audit)
            self.assertEqual(result,{})
            self.assertEqual(counts["no_sponsorship"],1)
            self.assertEqual(rejected[self.job.key],"Explicit no sponsorship")
            self.assertEqual(audit[self.job.key],"Explicit no sponsorship")

    def test_missing_and_future_dates_not_promoted(self):
        future = replace(self.job,posted=(self.today+timedelta(days=1)).isoformat())
        result,_ = main.match_all([future,replace(self.job,posted="")])
        self.assertEqual(result[self.job.key]["posted_date"],"")

    def test_target_title_and_eligibility(self):
        job=replace(self.job,title="Software Development Engineer II")
        result,_=main.match_all([job])
        self.assertIn(job.key,result)
        for invalid in (replace(job,title="Staff Software Development Engineer"),
                        replace(job,location="London, UK"),
                        replace(job,location="Remote"),
                        replace(job,description="Requires active security clearance.")):
            self.assertEqual(main.match_all([invalid])[0],{})


if __name__ == "__main__":
    unittest.main()
