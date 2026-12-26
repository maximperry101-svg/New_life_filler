import os
import unittest
from unittest.mock import patch
from fastapi.testclient import TestClient
import main
import nl_forms

class Filler(unittest.TestCase):
    def test_transferable_skills_are_grounded(self):
        job={"title":"Housekeeper", "company":"Lodge"}
        self.assertEqual(nl_forms.fit_answer({},job),"")
        p={"applicant":{"first_name":"Example"},"resume":{"skills":["Painting"]}}
        packet=main.render(job,p)
        self.assertIn("protect finished surfaces",packet["letter"])
        self.assertIn("guest rooms",packet["copy"]["How my experience fits this job"])
        self.assertNotIn("drywall",nl_forms.fit_answer(p,{"title":"Maintenance"}))

    def test_auth_and_packet(self):
        with patch.dict(os.environ, NL_FILL_TOKEN="test-fill", WORKER_TOKEN="test-owner"):
            c = TestClient(main.app)
            data = {"company":"Camp", "title":"Painter", "profile":{
                "applicant":{"first_name":"Sam","last_name":"Lee","email":"sam@example.org"},
                "resume":{"professional_summary":"Painting and repairs.","skills":["Repairs","Painting"],
                          "employment_history":[{"employer":"Studio","position":"Lead","duration":"2 years"}]}}}
            for route, method in [("/internal/packet","post"),("/letter","post"),("/internal/profile","get"),("/track","get")]:
                self.assertEqual(c.request(method,route,json=data).status_code,401)
            p=c.post("/internal/packet", json=data, headers={"Authorization":"Bearer test-fill"}).json()
            self.assertIn("Sam Lee",p["resume"])
            self.assertIn("2 years",p["resume"])
            self.assertIn("Painter position at Camp",p["letter"])
            self.assertEqual(p["status"],"draft")
            self.assertEqual(p["copy"]["Email"],"sam@example.org")
            self.assertEqual(nl_forms.match_field("Felony convictions?",nl_forms.build_answers(data["profile"],data))[0],"sensitive")
            self.assertNotIn("sam@example.org", c.get("/health").text)

if __name__=="__main__": unittest.main()

class Mobility(unittest.TestCase):
    @patch.dict(os.environ,NL_TRANSPORT_LINE="Reliable vehicle and valid driver’s license")
    def test_transport_in_header(self):
        p={"applicant":{"first_name":"Candidate","drivers_license":"valid"},"resume":{"skills":["Painting","Warehouse"]}}
        packet=main.render({"title":"Retail Sales Stocker","company":"Example"},p)
        self.assertIn("Reliable vehicle",packet["resume"].splitlines()[1])
        self.assertIn("license",packet["letter"].splitlines()[0])
        self.assertIn("stock",packet["copy"]["How my experience fits this job"])
        answers=nl_forms.build_answers(p,{})
        for field in ["Clean driving record?", "Valid driver license class", "CDL", "Auto insurance?", "Electrical license","Driver license number"]:
            self.assertNotEqual(nl_forms.match_field(field,answers)[0],"matched")
        self.assertEqual(nl_forms.match_field("Valid driver's license?",answers),("matched","Yes"))
        p["applicant"]["transport_line"]=""
        self.assertNotIn("Reliable vehicle",main.render({"title":"Painter","company":"Lodge"},p)["resume"])

class Forms(unittest.TestCase):
    def test_lodge_form_uses_actual_choice_and_review(self):
        p={"resume":{"skills":["Painting"]}}
        job={"title":"Guest Services Attendant","company":"Cascade Lodge"}
        packet=main.render(job,p)
        self.assertEqual(packet["copy"]["First choice on this form"],"Front Desk")
        self.assertIn("confirm",packet["copy"]["Availability for review"])
        self.assertIn("reservation",packet["copy"]["Skill I want to improve"])
        self.assertNotIn("age questions",packet["letter"])
        self.assertNotIn("Strongest attributes",main.render(job,{})["copy"])
        self.assertNotIn("First choice on this form",main.render({**job,"company":"Roadside Inn"},p)["copy"])

    def test_instructions_do_not_go_to_employers(self):
        for company,title,term in [("RenoSys","Travel Liner Installer","Indeed"),
                                   ("Lajitas Golf Resort","Hat Maker","references"),
                                   ("Aramark Nexus · Caprock","Housekeeper","room assignment")]:
            packet=main.render({"title":title,"company":company},{"resume":{"skills":["Painting"]}})
            self.assertIn(term," ".join(packet["review"]))
            self.assertNotIn(term,packet["letter"])
            self.assertEqual(packet["status"],"draft")
            self.assertEqual(packet["ai_calls_used"],0)

class QuestionHelper(unittest.TestCase):
    def test_matches_only_single_clear_fields(self):
        profile = {'applicant': {'first_name': 'Example', 'last_name': 'Candidate', 'email': 'example@example.org',
                                  'drivers_license': 'valid', 'relocation': 'no', 'weekends': 'available', 'overtime': 'available'}}
        job = {'title': 'Painter', 'company': 'Example'}
        for question,value in [('First name *','Example'), ('Full name','Example Candidate'),
                               ('Email address','example@example.org'), ('Valid driver’s license?','Yes'),
                               ('Are you available to work overtime?', 'Yes'), ('Position applied for','Painter')]:
            self.assertEqual(nl_forms.answer_question(profile,job,question),{'status':'matched','value':value})
        for question in ('Date of birth', 'Are you 18 years old?', 'Felony convictions?', 'Work authorization'):
            self.assertEqual(nl_forms.answer_question(profile,job,question),{'status':'sensitive','value':None})
        for question in ('First name and last name', 'Are you willing to relocate?', 'When can you relocate?',
                         'Phone number of previous supervisor', 'What is your desired compensation?', 'License number',
                         'Can you start on January 1?', 'What is your legal address?'):
            self.assertEqual(nl_forms.answer_question(profile,job,question),{'status':'unknown','value':None})

    @patch.dict(os.environ, NL_FILL_TOKEN='test-fill')
    def test_private_endpoint(self):
        c=TestClient(main.app)
        data={'title':'Painter','company':'Camp','question':'First name','profile':{'applicant':{'first_name':'Test'}}}
        self.assertEqual(c.post('/internal/answer',json=data).status_code,401)
        self.assertEqual(c.post('/internal/answer',json=data,headers={'Authorization':'Bearer test-fill'}).json(),
                         {'status':'matched','value':'Test'})
