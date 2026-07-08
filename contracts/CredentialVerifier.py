# v0.2.16
# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
from genlayer import *
import json
import typing
from dataclasses import dataclass

@allow_storage
@dataclass
class VerificationRecord:
    claim: str
    evidence_urls: str
    status: str              # VERIFIED | UNVERIFIED | PARTIALLY_VERIFIED
    evidence_strength: bigint # 0-100
    discrepancies: str
    verifier: str            # address of caller as hex string

def _norm_status(raw: str) -> str:
    # Normalize verification status to one of: VERIFIED, UNVERIFIED, PARTIALLY_VERIFIED.
    # Check UNVERIFIED before VERIFIED since UNVERIFIED contains the substring VERIFIED.
    v = str(raw or "").strip().upper().replace(" ", "_").replace("-", "_")
    if "UNVERIFIED" in v or "UNCONFIRM" in v or "FALSE" in v or "REJECT" in v or "INVALID" in v:
        return "UNVERIFIED"
    if "PARTIAL" in v or "INCONCLUSIVE" in v or "MIXED" in v or "UNCERTAIN" in v:
        return "PARTIALLY_VERIFIED"
    if "VERIFIED" in v or "CONFIRM" in v or "TRUE" in v or "VALID" in v or "ACCEPT" in v:
        return "VERIFIED"
    return "PARTIALLY_VERIFIED"  # default fallback

def _strength_band(s) -> int:
    # Convert evidence strength score to a band for comparison.
    # 0 = weak (0-35), 1 = moderate (36-70), 2 = strong (71-100)
    try:
        s = int(s)
    except Exception:
        s = 0
    if s <= 35:
        return 0
    if s <= 70:
        return 1
    return 2

@allow_storage
class Contract(gl.Contract):
    verifications: TreeMap[str, VerificationRecord]
    next_id: bigint
    total_verifications: bigint
    verified_count: bigint

    def __init__(self):
        self.next_id = bigint(0)
        self.total_verifications = bigint(0)
        self.verified_count = bigint(0)

    @gl.public.write
    def verify_credential(self, claim: str, verification_urls: str) -> None:
        if not claim or not claim.strip():
            raise gl.vm.UserError("claim must not be empty")
        if not verification_urls or not verification_urls.strip():
            raise gl.vm.UserError("verification_urls must not be empty")

        claim_clean = claim.strip()
        source_urls_clean = verification_urls.strip()

        urls = [u.strip() for u in source_urls_clean.split(",") if u.strip()]
        valid_urls = [u for u in urls if u.startswith("http://") or u.startswith("https://")]
        if not valid_urls:
            raise gl.vm.UserError("no valid URLs found in verification_urls")

        def leader_fn() -> str:
            parts = []
            any_success = False
            for url in valid_urls[:5]:  # Limit to 5 sources to stay within limits
                try:
                    page = gl.nondet.web.render(url, mode="text")
                    if page:
                        snippet = str(page).strip()[:3000]
                        parts.append(f"[Source: {url}]\n{snippet}")
                        any_success = True
                    else:
                        parts.append(f"[Source: {url}]\n(Empty content)")
                except Exception:
                    parts.append(f"[Source: {url}]\n(Failed to retrieve)")

            if not any_success:
                return json.dumps({
                    "status": "UNVERIFIED",
                    "evidence_strength": 0,
                    "discrepancies": "All evidence pages unreachable"
                }, sort_keys=True)

            evidence_text = "\n---\n".join(parts)[:6000]

            prompt = f"You are a credential verification specialist on a decentralized verification panel.\n" \
                     f"Cross-check the given claim against the provided evidence pages to determine its authenticity.\n\n" \
                     f"CLAIM TO VERIFY:\n{claim_clean}\n\n" \
                     f"EVIDENCE PAGES:\n" \
                     f"---\n" \
                     f"{evidence_text}\n" \
                     f"---\n\n" \
                     f"Instructions:\n" \
                     f"- Cross-reference the claim with information found on evidence pages.\n" \
                     f"- Look for name matches, dates, institutions, roles, or achievements mentioned.\n" \
                     f"- Consider the credibility and relevance of each evidence source.\n" \
                     f"Rules:\n" \
                     f"- VERIFIED: Evidence strongly and directly supports the claim from credible sources.\n" \
                     f"- PARTIALLY_VERIFIED: Some evidence supports the claim but with gaps or ambiguity.\n" \
                     f"- UNVERIFIED: No meaningful evidence supports the claim, or evidence contradicts it.\n" \
                     f"- If all evidence pages are empty or unreachable, status is UNVERIFIED with evidence_strength 0.\n" \
                     f"- evidence_strength: 0=no evidence, 50=moderate support, 100=conclusive proof.\n" \
                     f"Respond ONLY as JSON (no markdown, no extra text):\n" \
                     f'{{"status":"VERIFIED"|"UNVERIFIED"|"PARTIALLY_VERIFIED","evidence_strength":<integer 0-100>,"discrepancies":"<brief description of inconsistencies or None>"}}'

            try:
                res = gl.nondet.exec_prompt(prompt, response_format="json")
                raw_status = str(res.get("status", "PARTIALLY_VERIFIED"))
                raw_strength = res.get("evidence_strength", 0)
                raw_discrepancies = str(res.get("discrepancies", "None"))
            except Exception as e:
                raw_status = "PARTIALLY_VERIFIED"
                raw_strength = 0
                raw_discrepancies = f"LLM execution error: {str(e)}"

            status_norm = _norm_status(raw_status)
            try:
                strength_int = int(raw_strength)
            except Exception:
                strength_int = 0
            strength_clamped = max(0, min(100, strength_int))
            discrepancies_truncated = raw_discrepancies.strip()[:500]

            return json.dumps({
                "status": status_norm,
                "evidence_strength": strength_clamped,
                "discrepancies": discrepancies_truncated
            }, sort_keys=True)

        def validator_fn(leader_res: typing.Any) -> bool:
            if not isinstance(leader_res, gl.vm.Return):
                return False
            try:
                leader = json.loads(leader_res.calldata)
            except Exception:
                return False

            try:
                mine = json.loads(leader_fn())
            except Exception:
                return False

            if _norm_status(leader.get("status")) != _norm_status(mine.get("status")):
                return False

            if _strength_band(leader.get("evidence_strength")) != _strength_band(mine.get("evidence_strength")):
                return False

            return True

        raw = gl.vm.run_nondet_unsafe(leader_fn, validator_fn)
        p = json.loads(raw)

        sender_addr = gl.message.sender_address
        try:
            verifier_str = sender_addr.as_hex
        except Exception:
            verifier_str = str(sender_addr)

        res_status = _norm_status(p.get("status"))
        try:
            raw_strength_val = int(p.get("evidence_strength", 0))
        except Exception:
            raw_strength_val = 0
        res_strength = bigint(max(0, min(100, raw_strength_val)))
        res_discrepancies = str(p.get("discrepancies", "")).strip()[:500] or "None"

        rid = str(self.next_id)
        self.verifications[rid] = VerificationRecord(
            claim=claim_clean,
            evidence_urls=source_urls_clean,
            status=res_status,
            evidence_strength=res_strength,
            discrepancies=res_discrepancies,
            verifier=verifier_str
        )

        self.next_id = self.next_id + bigint(1)
        self.total_verifications = self.total_verifications + bigint(1)
        if res_status == "VERIFIED":
            self.verified_count = self.verified_count + bigint(1)

    @gl.public.view
    def get_verification(self, verification_id: str) -> str:
        if verification_id not in self.verifications:
            raise gl.vm.UserError("verification not found")
        r = self.verifications[verification_id]
        return json.dumps({
            "id": verification_id,
            "claim": r.claim,
            "evidence_urls": r.evidence_urls,
            "status": r.status,
            "evidence_strength": int(r.evidence_strength),
            "discrepancies": r.discrepancies,
            "verifier": r.verifier
        })

    @gl.public.view
    def get_all_verifications(self) -> str:
        records = []
        limit = int(self.next_id)
        for i in range(limit):
            key = str(i)
            if key in self.verifications:
                r = self.verifications[key]
                records.append({
                    "id": key,
                    "claim": r.claim,
                    "evidence_urls": r.evidence_urls,
                    "status": r.status,
                    "evidence_strength": int(r.evidence_strength),
                    "discrepancies": r.discrepancies,
                    "verifier": r.verifier
                })
        return json.dumps(records)

    @gl.public.view
    def get_verifications_by_status(self, status: str) -> str:
        records = []
        search_status = _norm_status(status)
        limit = int(self.next_id)
        for i in range(limit):
            key = str(i)
            if key in self.verifications:
                r = self.verifications[key]
                if r.status == search_status:
                    records.append({
                        "id": key,
                        "claim": r.claim,
                        "evidence_urls": r.evidence_urls,
                        "status": r.status,
                        "evidence_strength": int(r.evidence_strength),
                        "discrepancies": r.discrepancies,
                        "verifier": r.verifier
                    })
        return json.dumps(records)

    @gl.public.view
    def get_stats(self) -> str:
        total = int(self.total_verifications)
        verified = int(self.verified_count)
        rate = 0
        if total > 0:
            rate = int((verified * 100) / total)
        return json.dumps({
            "total_verifications": total,
            "verified_count": verified,
            "verification_rate": rate
        })
