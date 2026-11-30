import unittest
from tracker.bulk_index import COMPANIES,identity,plan,choose
class BulkTests(unittest.TestCase):
    def setUp(self):
        self.spec=next(s for s in COMPANIES if s[0]=="CVS Health")
        self.url="https://cvshealth.wd1.myworkdayjobs.com/en-US/CVS_Health_Careers/job/Remote/Senior-Software-Engineer_R0123456"
        self.item={"url":self.url,"title":"Senior Software Engineer","content":"Austin, TX. 5 years of software development experience."}
    def test_identity(self):
        self.assertEqual(identity(self.spec,self.url)[0],"R0123456")
        self.assertEqual(identity(self.spec,self.url.replace("myworkdayjobs.com","myworkdayjobs.com.example.org")),("",""))
        self.assertEqual(len(COMPANIES),10)
    def test_publish(self):
        u,a=plan(self.spec,[],{"R0123456":[self.item]},"now")
        self.assertEqual(len(a),1)
        self.assertEqual(a[0]["status"],"Pending verification")
        self.assertEqual(a[0]["company"],"CVS Health")
        old=dict(a[0],tracking_status="Applied",notes="keep")
        u,a=plan(self.spec,[(2,old)],{"R0123456":[self.item]},"later")
        self.assertFalse(a)
        self.assertEqual(u[0][1]["notes"],"keep")
    def test_filters(self):
        for change in [{"title":"Staff Software Engineer"},{"content":"Toronto, Canada. Software development."},{"content":"Austin, TX. 10 years of software engineering experience."},{"content":"Austin, TX. Visa sponsorship is not available."}]:
            self.assertEqual(plan(self.spec,[],{"R0123456":[dict(self.item,**change)]},"now"),([],[]))
    def test_rotation(self):
        self.assertEqual(len(choose(COMPANIES,{})),10)
        self.assertEqual(len(choose(COMPANIES,{s[0]:"now" for s in COMPANIES})),2)
if __name__=="__main__": unittest.main()
