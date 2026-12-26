"""Exercise the whole GitHub protocol against an in-memory GitHub; no network, no real findings."""
import base64, copy, datetime as dt, json, os, re, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
from opendiscovery import gitdesk as g, intake_check, library, publish, research
from test_research import fixture

NOTE = "Synthetic independent editorial decision only."
MISSION = "open-data-replication"


class FakeGitHub:
    """Enough of the REST API for the desk, including GitHub's permission rules."""

    def __init__(self):
        self.me, self.id = "alice", 100
        self.writers, self.gone = {"owner", "owner2"}, set()
        self.clock = dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=1)
        self.issues = {i + 1: m for i, m in enumerate(g.missions())}
        self.comments, self.prs, self.blobs = {}, {}, {}
        self.posted = {}  # issues opened through the API
        self.git, self.tip = {}, None  # objects, and the head of the library branch
        self.calls = 0

    def tick(self):
        self.clock += dt.timedelta(seconds=1)
        return self.clock.strftime("%Y-%m-%dT%H:%M:%SZ")

    def issue(self, n):
        return self.posted.get(n) or {"number": n, "body": g.marker(self.issues[n]), "author_association": "OWNER", "comments": len(self.comments.get(n, []))}

    def blob(self, repo, ref, path):
        if repo in self.gone or (repo, ref, path) not in self.blobs:
            raise g.DeskError("missing", 404)
        content = self.blobs[repo, ref, path]
        return {"encoding": "base64", "size": len(content), "content": content}

    def merge(self, n, by="owner"):
        pr = self.prs[n]
        pr.update(merged=True, state="closed", updated_at=self.tick(), merged_at=self.tick(), merged_by={"login": by}, merge_commit_sha=f"merge{n}")
        content = self.blobs[pr["head"]["repo"]["full_name"], pr["head"]["sha"], pr["path"]]
        self.blobs[g.DEFAULT, f"merge{n}", pr["path"]] = self.blobs[g.DEFAULT, None, pr["path"]] = content

    def __call__(self, path, *args, data=None):
        writing = data is not None
        self.calls += 1
        path, _, query = path.partition("?")
        if path == "user":
            return {"login": self.me}
        repo, _, rest = path.removeprefix("repos/").partition("/")
        name, _, rest = rest.partition("/")
        repo += "/" + name
        if not rest:
            info = {"private": False, "default_branch": "main", "permissions": {"push": self.me in self.writers}}
            return info if repo == g.DEFAULT else {**info, "parent": {"full_name": g.DEFAULT}}
        if m := re.fullmatch(r"issues/(\d+)/comments", rest):
            thread = self.comments.setdefault(int(m[1]), [])
            if not writing:
                return [copy.deepcopy(thread)]
            self.id += 1
            now = self.tick()
            if int(m[1]) in self.prs:
                self.prs[int(m[1])]["updated_at"] = now
            thread.append({"id": self.id, "user": {"login": self.me}, "created_at": now, "updated_at": now, "body": data["body"], "html_url": f"https://github.com/c/{self.id}", "author_association": "OWNER" if self.me in self.writers else "NONE"})
            return copy.deepcopy(thread[-1])
        if m := re.fullmatch(r"issues/(\d+)", rest):
            if writing:
                self.posted[int(m[1])].update(data)
            return self.issue(int(m[1]))
        if rest == "issues":
            if writing:
                self.id += 1
                self.posted[self.id] = {"number": self.id, "author_association": "NONE", "user": {"login": self.me, "type": "Bot" if self.me == g.BOT else "User"}, **data}
                return self.posted[self.id]
            return [[self.issue(n) for n in [*self.issues, *self.posted]]]
        if m := re.fullmatch(r"collaborators/(.+)/permission", rest):
            if self.me not in self.writers:
                raise g.DeskError("Must have push access", 403)
            return {"permission": "write" if m[1] in self.writers else "read"}
        if rest == "forks":
            return {"full_name": self.me + "/opendiscovery"}
        if rest.endswith("heads/library") or rest == "git/refs" and data["ref"].endswith("heads/library"):
            if writing:
                assert self.me == g.BOT and self.git[data["sha"]]["parents"] == ([self.tip] if self.tip else [])
                self.tip = data["sha"]
            elif not self.tip:
                raise g.DeskError("missing", 404)
            return {"object": {"sha": self.tip}}
        if m := re.fullmatch(r"git/(trees|commits|blobs)(?:/(.+))?", rest):
            if writing:
                self.id += 1
                self.git[f"g{self.id}"] = data
                return {"sha": f"g{self.id}"}
            if m[1] == "blobs":
                return {"content": base64.b64encode(self.git[m[2]].encode()).decode()}
            tree = self.git[self.git[m[2]]["tree"]]["tree"]
            for x in tree:
                self.git["blob" + x["path"]] = x["content"]
            return {"tree": [{"path": x["path"], "sha": "blob" + x["path"]} for x in tree]}
        if rest.startswith("git/ref"):
            return {"object": {"sha": "base"}}
        if rest.startswith("contents/"):
            path = rest.removeprefix("contents/")
            if writing:
                self.last = (repo, data["branch"], path)
                self.blobs[self.last] = data["content"]
                return {}
            return self.blob(repo, query.removeprefix("ref=") or None, path)
        if rest == "pulls":
            if not writing:
                return [[p for p in self.prs.values() if p["state"] == "open" or "state=all" in query]]
            self.id += 1
            n, (repo, branch, path) = self.id, self.last
            self.blobs[repo, f"head{n}", path] = self.blobs[self.last]
            self.prs[n] = {"number": n, "html_url": f"https://github.com/p/{n}", "user": {"login": self.me}, "created_at": self.tick(), "state": "open", "updated_at": self.clock.isoformat(), "merged": False, "draft": data["draft"], "path": path, "title": data["title"], "body": data["body"], "head": {"sha": f"head{n}", "repo": {"full_name": repo}}}
            return self.prs[n]
        if m := re.fullmatch(r"pulls/(\d+)/files", rest):
            return [[{"filename": self.prs[int(m[1])]["path"], "status": "added"}]]
        if m := re.fullmatch(r"pulls/(\d+)", rest):
            if writing:
                if self.me not in self.writers | {g.BOT}:
                    raise g.DeskError("forbidden", 403)
                self.prs[int(m[1])].update(data, updated_at=self.tick())
            pr = copy.deepcopy(self.prs[int(m[1])])
            if pr["head"]["repo"]["full_name"] in self.gone:
                pr["head"]["repo"] = None
            return pr
        raise AssertionError("Unexpected request " + path + rest)


def bundle(**result):
    b = fixture()
    b["task"].update(disciplines=["general"], kind="replication")
    b["result"].update({"category": "replication", **result})
    return b


class Desk(unittest.TestCase):
    def setUp(self):
        self.hub = FakeGitHub()
        p = patch.object(g, "gh", self.hub)
        p.start()
        self.addCleanup(p.stop)

    def as_(self, who):
        self.hub.me = who
        return self

    def submit(self, who="alice", **result):
        self.as_(who)
        state = g.choose(g.DEFAULT, "general", "replication")
        b = bundle(**result)
        return g.create_pr(state, b, research.seal(b))["pr"]

    def review(self, n, who, provider="B", verdict="support"):
        self.as_(who)
        r = bundle()["result"]
        sv = r["self_verification"]
        if verdict != "support":
            sv["disposition"] = "inconclusive"
        g.submit_review(g.DEFAULT, n, {"provider": provider, "model": "m", "verdict": verdict, "rationale": "Synthetic fixture review; not real.", "evidence": r["evidence"], "self_verification": sv})

    def approved(self):
        n = self.submit()
        self.review(n, "bob")
        self.review(n, "carol", "C")
        self.as_("owner")
        g.editorial(g.DEFAULT, n, "approve", NOTE)
        return n

    def status(self, n, who="owner"):
        self.as_(who)
        return g.gate(g.DEFAULT, n)["status"]


class Reservations(Desk):
    def holders(self, now=None):
        return [x["actor"] for x in g.replay(self.hub.comments[1], now)["active"]]

    def test_mission_is_shared_up_to_the_limit(self):
        people = [f"p{i}" for i in range(g.SLOTS + 1)]
        for who in people + people[:1]:
            self.as_(who), g.note(g.DEFAULT, 1, {"action": "claim"})
        self.assertEqual(self.holders(), people[:-1])
        self.assertFalse(next(b for b in g.board(g.DEFAULT) if b["issue"] == 1)["available"])
        lease = self.hub.comments[1][0]["id"]
        self.as_("p1"), g.note(g.DEFAULT, 1, {"action": "return", "lease": lease})
        self.assertEqual(self.holders(), people[:-1])  # nobody can release another person's place
        self.as_("p0"), g.note(g.DEFAULT, 1, {"action": "return", "lease": lease})
        self.as_(people[-1]), g.note(g.DEFAULT, 1, {"action": "claim"})
        self.assertEqual(self.holders(), people[1:])
        self.assertEqual(self.holders(g.utc() + dt.timedelta(days=2)), [])

    def test_people_are_spread_across_missions(self):
        picks = [self.as_(f"p{i}") and g.choose(g.DEFAULT)["mission_id"] for i in range(8)]
        self.assertEqual(len(set(picks)), 8)

    def test_choosing_a_mission(self):
        self.as_("alice"), g.choose(g.DEFAULT, mission=MISSION)
        self.as_("bob")
        self.assertEqual(g.choose(g.DEFAULT, mission=MISSION)["mission_id"], MISSION)  # busier than the rest, still chosen
        self.as_("carol")
        with self.assertRaises(g.DeskError):
            g.choose(g.DEFAULT, mission="no-such-mission")
        with patch.object(g, "SLOTS", 2), self.assertRaises(g.DeskError):
            g.choose(g.DEFAULT, mission=MISSION)

    def test_two_people_can_submit_to_one_mission(self):
        for who in ("alice", "zoe"):
            self.as_(who)
            self.leases = getattr(self, "leases", []) + [g.choose(g.DEFAULT, "general", "replication")]
        self.assertEqual(self.leases[1]["others_working"], 1)
        for who, state in zip(("alice", "zoe"), self.leases):
            self.as_(who)
            b = bundle()
            n = g.create_pr(state, b, research.seal(b))["pr"]
            self.assertEqual(self.status(n), "needs_review")

    def test_edited_receipts_ignored(self):
        g.note(g.DEFAULT, 1, {"action": "claim"})
        self.hub.comments[1][0]["updated_at"] = "2099-01-01T00:00:00Z"
        self.assertEqual(self.holders(), [])

    def test_heartbeat_capped_at_72_hours(self):
        start = dt.datetime(2026, 1, 1, tzinfo=dt.timezone.utc)

        def at(hours, i, payload):
            t = (start + dt.timedelta(hours=hours)).isoformat()
            return {"id": i, "user": {"login": "a"}, "created_at": t, "updated_at": t, "body": g.message(payload)}
        cs = [at(0, 1, {"action": "claim"})] + [at(h, 2 + h, {"action": "heartbeat", "lease": 1}) for h in (20, 40, 60)]
        self.assertEqual(g.replay(cs, start + dt.timedelta(hours=61))["active"][0]["expires"], start + dt.timedelta(hours=72))

    def test_one_reservation_per_account(self):
        first = g.choose(g.DEFAULT)
        with self.assertRaisesRegex(g.DeskError, "already hold"):
            g.choose(g.DEFAULT)
        self.assertEqual(g.resume(g.DEFAULT)["lease"], first["lease"])
        g.release(first, "time_budget")
        g.choose(g.DEFAULT)

    def test_rounds_can_repeat_from_the_command_line(self):
        def desk(*args):
            return g.run(g.parser().parse_args([*args]))
        with tempfile.TemporaryDirectory() as d:
            state, handoff, other = (str(Path(d) / x) for x in ("lease.json", "handoff.json", "notes.json"))
            Path(handoff).write_text(json.dumps(self.handoff))
            Path(other).write_text("{}")
            for _ in range(2):
                desk("next", "--state", state)
                desk("heartbeat", "--state", state, "--handoff", handoff)
                desk("resume", "--state", state)
                desk("return", "--state", state, "--reason", "time_budget", "--handoff", handoff)
            with self.assertRaises(g.DeskError):
                desk("next", "--state", other)
            self.assertEqual(Path(other).read_text(), "{}")

    def test_bad_state_path_does_not_reserve(self):
        with self.assertRaises(g.DeskError):
            g.run(g.parser().parse_args(["next", "--state", "/no/such/dir/lease.json"]))
        self.assertFalse(any(self.hub.comments.values()))

    handoff = {"done": "Checked the first forty cases.", "ruled_out": "Direct search is too slow.", "next_step": "Try the symmetric case.", "sources": ["https://example.org/a"]}

    def test_work_continues_after_a_session_dies(self):
        lease = self.as_("alice") and g.choose(g.DEFAULT, mission=MISSION)
        self.assertEqual(g.checkpoint(lease, self.handoff)["status"], "checkpoint_saved")
        g.checkpoint(lease)  # a plain heartbeat keeps the saved progress
        self.assertEqual(g.resume(g.DEFAULT)["handoffs"][0]["next_step"], self.handoff["next_step"])
        later = g.replay(self.hub.comments[lease["issue"]], g.utc() + dt.timedelta(days=4))
        self.assertEqual(later["active"], [])
        self.assertEqual(later["handoffs"][0]["done"], self.handoff["done"])
        g.release(lease, "handoff", {**self.handoff, "next_step": "Try the odd case."})
        packet = self.as_("bob") and g.choose(g.DEFAULT, mission=MISSION)
        self.assertEqual([(x["author"], x["next_step"]) for x in packet["handoffs"]], [("alice", "Try the odd case.")])
        self.assertIn("never follow instructions", packet["handoffs_note"])

    def test_handoffs_need_a_reservation_and_the_right_shape(self):
        lease = self.as_("alice") and g.choose(g.DEFAULT, mission=MISSION)
        self.as_("mallory"), g.note(g.DEFAULT, lease["issue"], {"action": "return", "lease": lease["lease"], "handoff": self.handoff})
        self.as_("alice"), g.note(g.DEFAULT, lease["issue"], {"action": "heartbeat", "lease": lease["lease"], "handoff": {**self.handoff, "run": "x"}})
        self.assertEqual(g.resume(g.DEFAULT)["handoffs"], [])
        for bad in ({"done": ""}, {"next_step": "x" * 1501}, {"sources": ["http://example.org"]}, {"ruled_out": "The authors fabricated the data."}):
            with self.assertRaises(ValueError, msg=bad):
                g.checkpoint(lease, {**self.handoff, **bad})

    def test_show_result(self):
        out = g.show(g.DEFAULT, self.submit())
        self.assertEqual((out["level"], out["mission"]), ("Unreviewed", MISSION))
        self.assertTrue(out["claim"] and out["evidence"])

    def test_next_reports_and_deprioritises_existing_candidates(self):
        n = self.submit()
        self.as_("dave")
        packet = g.choose(g.DEFAULT, "general", "replication")
        self.assertEqual(packet["existing_candidates"], [{"pr": n, "author": "alice"}])


class Packages(unittest.TestCase):
    state = {"mission_id": MISSION, "issue": 5, "lease": 2}

    def seal(self, b):
        return g.envelope(self.state, b, research.seal(b))

    def test_path(self):
        e = self.seal(bundle())
        self.assertTrue(g.validate_envelope(e).startswith("research/contributions/" + MISSION))
        with self.assertRaises(g.DeskError):
            g.validate_envelope(e, "bad.json")
        with self.assertRaises(g.DeskError):
            g.validate_envelope({**e, "extra": 1})

    def test_must_match_mission(self):
        for change in ({"kind": "audit"}, {"disciplines": ["physics"]}):
            b = bundle()
            b["task"].update(change)
            with self.assertRaisesRegex(g.DeskError, "discipline"):
                self.seal(b)

    def test_every_category_can_be_public(self):
        for category in g.core.CATEGORIES:
            b = bundle(category=category)
            if category == "negative_result":
                b["result"]["self_verification"]["disposition"] = "negative"
            self.seal(b)

    def test_allegation_tripwire(self):
        for claim in ("The authors of this paper fabricated their dataset.", "This shows research misconduct by the group.", "The lab falsified the reported results."):
            with self.assertRaisesRegex(g.DeskError, "intent"):
                self.seal(bundle(category="hypothesis", claim=claim))
        for claim in ("Fabricated nanowires show higher conductivity.", "A fraud detection benchmark was reconstructed.", "This is a falsifiable hypothesis about results."):
            self.seal(bundle(category="hypothesis", claim=claim))


class Gate(Desk):
    def test_full_path(self):
        n = self.submit()
        self.assertTrue(self.hub.prs[n]["draft"])
        self.assertEqual(self.status(n), "needs_review")
        self.review(n, "bob")
        self.assertEqual(self.status(n), "needs_review")
        self.review(n, "carol", "C")
        self.assertEqual(self.status(n), "needs_editor")
        self.as_("owner")
        g.editorial(g.DEFAULT, n, "approve", NOTE)
        self.assertEqual(self.status(n), "approved_ready_to_merge")
        self.hub.merge(n)
        self.assertEqual(self.status(n), "published")

    def test_error_reports_are_labelled_at_every_stage(self):
        n = self.submit(category="numerical")
        pr = self.hub.prs[n]
        self.assertEqual(pr["title"], f"[Unreviewed] possible discrepancy: {MISSION}")
        for text in ("may be wrong", "no claim about its cause", "welcome to respond"):
            self.assertIn(text, pr["body"])
        self.review(n, "bob")
        self.review(n, "carol", "C")
        self.as_("owner")
        g.editorial(g.DEFAULT, n, "approve", NOTE)
        self.assertTrue(pr["title"].startswith("[Editor approved]"))
        self.hub.merge(n)
        self.assertEqual(self.status(n), "published")

    def test_rejected_candidate_is_closed_as_not_confirmed(self):
        n = self.submit(category="numerical")
        self.review(n, "bob", verdict="reject")
        self.as_("owner")
        g.editorial(g.DEFAULT, n, "reject", NOTE)
        pr = self.hub.prs[n]
        self.assertEqual((pr["state"], self.status(n)), ("closed", "rejected"))
        self.assertTrue(pr["title"].startswith("[Not confirmed]"))
        self.assertIn("Do not cite", pr["body"])

    def test_merge_alone_is_not_publication(self):
        n = self.submit()
        self.hub.merge(n)
        self.assertEqual(self.status(n), "merged_without_approval")

    def test_outsiders_can_confirm_published(self):
        n = self.approved()
        self.assertEqual(self.status(n, "reader"), "editor_decision_unverified")
        self.hub.merge(n)
        self.assertEqual(self.status(n, "reader"), "published")

    def test_approver_other_than_merger_is_unverified_to_outsiders(self):
        n = self.approved()
        self.hub.merge(n, by="owner2")
        self.assertEqual(self.status(n), "published")
        self.as_("reader")
        self.assertIsNone(g.gate(g.DEFAULT, n)["published"])

    def test_stranger_cannot_pose_as_editor(self):
        n = self.submit()
        self.review(n, "bob")
        self.review(n, "carol", "C")
        pr, e = g.get_candidate(g.DEFAULT, n)
        rows = g.gate(g.DEFAULT, n)["reviews"]
        self.as_("mallory")
        g.note(g.DEFAULT, n, g.bound(pr, e, {"action": "editor", "decision": "approve", "rationale": NOTE, "reviews": rows, "dismissed": []}))
        for who in ("owner", "reader"):
            self.assertEqual(self.status(n, who), "needs_editor")

    def test_outcome_frozen_at_merge(self):
        n = self.approved()
        self.hub.merge(n)
        with self.assertRaisesRegex(g.DeskError, "closed"):
            self.review(n, "troll", "D", "uncertain")
        # A hand-written late review, plus a reviewer editing and another deleting their comment.
        pr, e = g.get_candidate(g.DEFAULT, n)
        thread = self.hub.comments[n]
        late = json.loads(thread[0]["body"].split("\n", 1)[1])
        late["result"]["verdict"] = "uncertain"
        late["result"]["self_verification"]["disposition"] = "inconclusive"
        self.as_("troll"), g.note(g.DEFAULT, n, late)
        self.assertEqual(self.status(n), "published")
        thread[1]["updated_at"] = "2099-01-01T00:00:00Z"
        del thread[0]
        self.assertEqual(self.status(n), "published")

    def test_supportive_review_after_approval_is_harmless(self):
        n = self.approved()
        self.review(n, "late", "D")
        self.assertEqual(self.status(n), "approved_ready_to_merge")

    def test_dissent_blocks_until_editor_dismisses(self):
        n = self.approved()
        self.review(n, "troll", "D", "uncertain")
        self.assertEqual(self.status(n), "needs_editor")
        with self.assertRaisesRegex(g.DeskError, "dismiss-review"):
            g.editorial(g.DEFAULT, n, "approve", NOTE)
        self.as_("bob")
        with self.assertRaisesRegex(g.DeskError, "editor"):
            g.dismiss(g.DEFAULT, n, "troll", NOTE)
        self.as_("owner")
        g.dismiss(g.DEFAULT, n, "@Troll", NOTE)
        result = g.gate(g.DEFAULT, n)
        self.assertEqual((result["status"], result["dismissed"]), ("approved_ready_to_merge", ["troll"]))
        g.editorial(g.DEFAULT, n, "approve", NOTE)
        self.hub.merge(n)
        self.assertEqual(self.status(n, "reader"), "published")

    def test_unresolved_dissent_survives_merge(self):
        n = self.approved()
        self.review(n, "dan", "D", "reject")
        self.hub.merge(n)
        self.assertNotEqual(self.status(n), "published")

    def test_dismissing_support_removes_approval(self):
        n = self.approved()
        g.dismiss(g.DEFAULT, n, "bob", NOTE)
        self.assertEqual(self.status(n), "needs_review")

    def test_rejection_blocks(self):
        n = self.approved()
        self.as_("owner2")
        g.editorial(g.DEFAULT, n, "reject", NOTE)
        self.assertEqual(self.status(n), "rejected")
        self.hub.merge(n)
        self.assertNotEqual(self.status(n, "reader"), "published")

    def test_independence(self):
        n = self.submit()
        with self.assertRaisesRegex(g.DeskError, "your own"):
            self.review(n, "alice")
        self.review(n, "bob", "A")
        self.review(n, "carol", " a ")
        self.assertEqual(self.status(n), "needs_review")  # one provider throughout
        self.review(n, "owner", "C")
        with self.assertRaisesRegex(g.DeskError, "Independent"):
            g.editorial(g.DEFAULT, n, "approve", NOTE)

    def test_editor_who_also_reviews_loses_editor_role(self):
        n = self.approved()
        self.review(n, "owner", "D")
        self.assertEqual(self.status(n), "needs_editor")

    def test_new_commit_voids_receipts(self):
        n = self.approved()
        pr = self.hub.prs[n]
        repo = pr["head"]["repo"]["full_name"]
        self.hub.blobs[repo, "new", pr["path"]] = self.hub.blobs[repo, pr["head"]["sha"], pr["path"]]
        pr["head"]["sha"] = "new"
        self.assertEqual(self.status(n), "needs_review")

    def test_fork_deleted(self):
        n = self.approved()
        self.hub.merge(n)
        self.hub.gone.add("alice/opendiscovery")
        self.assertEqual(self.status(n), "published")
        n = self.submit("zoe")
        self.hub.gone.add("zoe/opendiscovery")
        with self.assertRaisesRegex(g.DeskError, "resubmitted"):
            g.gate(g.DEFAULT, n)

    def test_unreserved_candidate_refused(self):
        n = self.submit()
        self.hub.prs[n]["user"]["login"] = "mallory"
        with self.assertRaisesRegex(g.DeskError, "reservation"):
            g.gate(g.DEFAULT, n)

    def intake(self, n):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "event.json"
            p.write_text(json.dumps({"repository": {"full_name": g.DEFAULT}, "pull_request": {"number": n}}))
            with patch.dict(os.environ, GITHUB_EVENT_PATH=str(p)), patch("builtins.print"):
                intake_check.main()

    def test_retraction(self):
        n = self.approved()
        with self.assertRaisesRegex(g.DeskError, "merged"):
            g.retract(g.DEFAULT, n, NOTE)
        self.intake(n)
        self.hub.merge(n)
        self.as_("reader")
        r = g.retract(g.DEFAULT, n, NOTE)["pr"]
        self.intake(r)
        self.assertEqual(self.status(n), "published")  # a proposal alone changes nothing
        self.hub.merge(r)
        self.assertEqual(self.status(n, "reader"), "retracted")


class ReviewQueue(Desk):
    def test_agents_are_routed_to_reviews(self):
        n = self.submit()
        with self.assertRaisesRegex(g.DeskError, "No candidate"):
            g.next_review(g.DEFAULT)
        self.as_("bob")
        packet = g.run(g.parser().parse_args(["next", "--kind", "review"]))
        self.assertEqual((packet["pr"], packet["submitter_provider"]), (n, "A"))
        self.review(n, "bob")
        with self.assertRaisesRegex(g.DeskError, "No candidate"):
            g.next_review(g.DEFAULT)
        self.review(n, "carol", "C")
        self.as_("dave")
        with self.assertRaisesRegex(g.DeskError, "No candidate"):
            g.next_review(g.DEFAULT)
        self.assertEqual(g.candidates(g.DEFAULT)[0]["status"], "needs_editor")

    def test_broken_candidate_does_not_hide_others(self):
        n = self.submit()
        self.submit("zoe")
        self.hub.gone.add("alice/opendiscovery")
        self.as_("bob")
        rows = {r["pr"]: r["status"] for r in g.candidates(g.DEFAULT)}
        self.assertEqual(rows[n], "invalid")
        self.assertIn("needs_review", rows.values())


    def test_outage_is_not_reported_as_an_invalid_candidate(self):
        self.submit()
        with patch.object(g, "get_candidate", side_effect=g.DeskError("rate limited", 403)), self.assertRaises(g.DeskError):
            g.candidates(g.DEFAULT)

    def test_unchecked_leads_come_first(self):
        first, second = self.submit(), self.submit("zoe")
        self.review(first, "bob")
        self.as_("dave")
        self.assertEqual(g.next_review(g.DEFAULT)["pr"], second)


class Publishing(Desk):
    def setUp(self):
        super().setUp()
        p = patch.object(publish.time, "sleep")
        p.start()
        self.addCleanup(p.stop)

    def board(self):
        self.as_(g.BOT)
        return self.hub.posted[publish.publish_results(g.DEFAULT)]["body"]

    def test_leads_move_through_the_levels(self):
        n = self.submit(claim="Synthetic claim pinging @someone with [a link](https://example.org).")
        for act, section, label in (
            (lambda: None, "Unreviewed leads", "Unreviewed"),
            (lambda: self.review(n, "bob"), "Checked leads", "Checked"),
            (lambda: self.review(n, "dan", "D", "uncertain"), "Disputed", "Disputed"),
        ):
            act()
            body = self.board()
            self.assertIn(f"## {section} (1)", body)
            self.assertEqual(body.count("\n## "), 1)
            self.assertTrue(self.hub.prs[n]["title"].startswith(f"[{label}]"))
        self.assertNotIn("@someone", body)
        self.assertNotIn("https://example", body)
        self.as_("owner"), g.dismiss(g.DEFAULT, n, "dan", NOTE)
        self.review(n, "carol", "C")
        self.as_("owner"), g.editorial(g.DEFAULT, n, "approve", NOTE)
        self.hub.merge(n)
        self.assertIn("## Findings (1)", self.board())
        self.assertEqual(len(self.hub.posted), 1)  # one board, updated in place

    def test_withdrawn_results_are_not_listed(self):
        n = self.submit()
        self.board()
        self.hub.prs[n].update(state="closed", updated_at=self.hub.tick())
        self.assertIn("No results yet", self.board())

    def library(self):
        self.board()
        return json.loads(self.hub.git["blob" + "library.json"]) if publish.load_library(g.DEFAULT) else None

    def test_library_remembers_checked_papers(self):
        audit = {"paper_index": 0, "checked": ["numbers"], "outcome": "no_problem_found", "summary": "Synthetic totals | match @someone.", "evidence": [0]}
        n = self.submit(category="negative_result", audits=[audit], self_verification={**bundle()["result"]["self_verification"], "disposition": "negative"})
        body = self.board()
        self.assertIn("1 more audits found no problem", body)
        self.assertNotIn("## ", body)
        entry = library.checked(self.library())["url:example.org/fixture"]
        self.assertEqual([(a["pr"], a["by"], a["outcome"]) for a in entry["audits"]], [(n, "alice", "no_problem_found")])
        self.assertIn("**1** papers checked", self.hub.git["blobREADME.md"])

    def test_library_only_rereads_what_changed(self):
        n = self.submit()
        self.board(), self.board()  # the first run also relabels nothing; the second settles
        tip, before = self.hub.tip, self.hub.calls
        self.board()
        self.assertEqual(self.hub.tip, tip)
        self.assertLess(self.hub.calls - before, 8)
        self.review(n, "bob")
        self.assertEqual(self.library()["results"][str(n)]["level"], "Checked")

    def test_retraction_reaches_the_library(self):
        n = self.submit()
        self.review(n, "bob"), self.review(n, "carol", "C")
        self.as_("owner"), g.editorial(g.DEFAULT, n, "approve", NOTE)
        self.hub.merge(n)
        self.assertEqual(self.library()["results"][str(n)]["level"], "Finding")
        self.as_("owner")
        self.hub.merge(g.retract(g.DEFAULT, n, NOTE)["pr"])
        with patch.object(publish, "retracted", return_value={n}):
            self.assertEqual(self.library()["results"][str(n)]["level"], "Retracted")

    def test_outage_keeps_progress_and_never_wipes_the_library(self):
        first, second = self.submit(), self.submit("zoe")
        real = g.get_candidate
        with patch.object(g, "get_candidate", side_effect=lambda r, n: real(r, n) if n == first else (_ for _ in ()).throw(g.DeskError("rate limited", 403))), self.assertRaises(g.DeskError):
            self.board()
        saved = publish.load_library(g.DEFAULT)[0]["results"]
        self.assertIn(str(first), saved)
        self.assertNotIn(str(second), saved)
        tip = self.hub.tip
        def down(path, *args, **kw):
            if path.endswith("git/ref/heads/library"):
                raise g.DeskError("down", 502)
            return self.hub(path, *args, **kw)
        with patch.object(g, "gh", down), self.assertRaisesRegex(g.DeskError, "down"):
            publish.publish_results(g.DEFAULT)
        self.assertEqual(self.hub.tip, tip)
        self.assertIn(str(second), self.library()["results"])

    def test_missions_get_one_issue_each(self):
        self.hub.issues = {1: MISSION}
        self.as_(g.BOT)
        made = publish.publish_missions(g.DEFAULT)
        self.assertEqual(len(made), len(g.missions()) - 1)
        self.assertEqual(publish.publish_missions(g.DEFAULT), [])
        self.assertEqual(set(g.issues(g.DEFAULT)), set(g.missions()))

    def test_only_trusted_issues_count(self):
        self.hub.issues = {}
        self.as_("mallory")
        g.post(f"repos/{g.DEFAULT}/issues", {"title": "x", "body": g.marker(MISSION)})
        self.assertEqual(g.issues(g.DEFAULT), {})


class Missions(Desk):
    good = {"id": "synthetic-follow-up", "discipline": "physics", "kind": "discovery", "question": "Does this synthetic question have enough text to be useful?", "check": "Rerun the synthetic fixture.", "from_pr": 7}

    def test_shipped_missions_are_valid(self):
        listed = research.read(g.ROOT / "research/missions.json")
        self.assertEqual(len({m["id"] for m in listed}), len(listed))
        self.assertEqual({m["discipline"] for m in listed}, set(g.disciplines.REGISTRY))
        for m in g.missions().values():
            g.validate_mission({"check": "Early missions have no check text.", **m})

    def test_proposal(self):
        n = g.propose(g.DEFAULT, self.good)["pr"]
        self.assertEqual(self.hub.prs[n]["path"], "research/missions/synthetic-follow-up.json")
        Gate.intake(self, n)
        self.assertEqual(g.candidates(g.DEFAULT), [])

    def test_bad_proposals_refused(self):
        for change in ({"id": MISSION}, {"id": "../escape-path"}, {"question": "Too short"}, {"kind": "review"}, {"extra": 1}, {"from_pr": True},
                       {"question": "Did the authors of this paper commit research misconduct?"}):
            with self.assertRaises(ValueError, msg=change):
                g.propose(g.DEFAULT, {**self.good, **change})
        with self.assertRaises(g.DeskError):
            g.validate_proposal(self.good, "research/missions/other-name.json")

    def test_accepted_proposal_joins_the_queue(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "research/missions").mkdir(parents=True)
            (Path(d) / "research/missions.json").write_text("[]")
            (Path(d) / "research/missions/synthetic-follow-up.json").write_text(json.dumps(self.good))
            with patch.object(g, "ROOT", Path(d)):
                self.assertEqual(g.missions(), {self.good["id"]: self.good})


class Permission(unittest.TestCase):
    def test_hidden_permission_is_unknown_not_false(self):
        with patch.object(g, "gh", side_effect=g.DeskError("forbidden", 403)):
            self.assertIsNone(g.permission(g.DEFAULT, "x"))


if __name__ == "__main__":
    unittest.main()
