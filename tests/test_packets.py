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
