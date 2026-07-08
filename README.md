# CredentialVerifier: Decentralized Credential Verification Primitive

`CredentialVerifier` is a reusable, standalone Intelligent Contract primitive built on **GenLayer**. It is designed to perform decentralized, multi-source verification of claims (e.g. degrees, job experience, open-source contributions, or certificates) using public web URLs as evidence. 

By fetching content from multiple web resources and utilizing consensus-level LLM analysis, it provides a tamper-proof and trustless verification oracle directly on-chain.

---

## 💡 Concept & Use Cases

Traditional smart contracts cannot verify off-chain achievements without relying on centralized oracles or Identity Providers (IdPs). `CredentialVerifier` uses GenLayer's unique ability to execute non-deterministic actions (web fetching and LLM calls) within the consensus layer. This allows a decentralized committee of validators to read, verify, and agree on the veracity of a claim.

### Integration Ideas for Builders:
1. **Decentralized Identity (DID)**: Add verifiable off-chain credentials to user profiles (e.g., verifying a GitHub contribution or LinkedIn role).
2. **Web3 Recruitment & Hiring**: Employers can request candidates to register their credentials on-chain, backed by consensus verification.
3. **DAO Membership & Sybil Resistance**: Restrict DAO entry or voting weight to members who have verified specific achievements or credentials.
4. **Reputation Protocols**: Build composite trust scores based on the count and strength of verified credentials.
5. **KYC-lite**: Verify basic public claims (e.g., business registrations or professional licensing) without requiring sensitive identity documents.

---

## 🛠️ Public API Reference

### Struct: `VerificationRecord`
Each verification result is persisted on-chain using this structure:
- `claim` (`str`): The claim text submitted for verification (e.g. `"Alice graduated from MIT in 2024"`).
- `evidence_urls` (`str`): Comma-separated list of URLs provided as evidence.
- `status` (`str`): The verified status. One of:
  - `VERIFIED`: The evidence strongly and directly supports the claim.
  - `PARTIALLY_VERIFIED`: The evidence supports the claim but with some gaps or discrepancies.
  - `UNVERIFIED`: The evidence does not support the claim, is contradictory, or all pages are unreachable.
- `evidence_strength` (`bigint`): Score from `0` to `100` representing evidence strength.
- `discrepancies` (`str`): Description of any gaps, contradictions, or error messages (truncated to 500 characters).
- `verifier` (`str`): Hex address of the caller who triggered the verification transaction.

### Public Write Methods

#### `verify_credential(claim: str, verification_urls: str) -> None`
Main entry point. Parse URLs, render pages, execute the LLM evaluation under consensus, and save the result.
- **Validations**:
  - Raises `UserError` if `claim` or `verification_urls` is empty/whitespace.
  - Raises `UserError` if no valid URLs starting with `http://` or `https://` are found.
- **Rules**:
  - Fetches up to 5 URLs.
  - Limits each site retrieval to 3,000 characters and joins them (max 6,000 characters overall).
  - If all pages fail to load or return empty content, it immediately saves the record with status `UNVERIFIED` and strength `0`.

### Public View Methods

#### `get_verification(verification_id: str) -> str`
Retrieves a single verification record by its ID. Returns a JSON string of the `VerificationRecord`.
- **Error**: Raises a `UserError` if the ID does not exist.

#### `get_all_verifications() -> str`
Returns a JSON-serialized list of all verification records stored in the contract.

#### `get_verifications_by_status(status: str) -> str`
Filters and returns a JSON list of records matching the given status (case-insensitive, e.g. `"verified"` or `"unverified"`).

#### `get_stats() -> str`
Returns a JSON summary of aggregate statistics:
- `total_verifications` (`int`): Total records processed.
- `verified_count` (`int`): Number of records with `VERIFIED` status.
- `verification_rate` (`int`): Percentage of total verifications that succeeded.

---

## 🤝 Consensus Mechanics

Since LLM outputs are naturally non-deterministic, `CredentialVerifier` uses a custom validation loop to ensure nodes can agree on the verdict without requiring exact character matching:
```python
gl.vm.run_nondet_unsafe(leader_fn, validator_fn)
```

1. **Leader Execution (`leader_fn`)**:
   The leader crawls up to 5 URLs, aggregates the text, queries the LLM with a detailed prompt, normalizes the status via standard rules (e.g. checking `UNVERIFIED` before `VERIFIED`), clamps strength to `0-100`, and returns a JSON string.

2. **Validator Verification (`validator_fn`)**:
   Every validator node executes `leader_fn` independently and compares the leader's proposal to its own using:
   - **Status Match**: The normalized status string (`VERIFIED`, `UNVERIFIED`, or `PARTIALLY_VERIFIED`) must match exactly.
   - **Evidence Strength Band Match**: The confidence scores must fall into the same band:
     - `Band 0` (0-35): Weak / No support
     - `Band 1` (36-70): Moderate support
     - `Band 2` (71-100): Strong support
   - **Discrepancies Bypass**: Word-by-word variations in the textual description of discrepancies are bypassed to prevent consensus failures.

If the majority of validators agree, the transaction succeeds and is committed to storage.

---

## 🚀 Local Testing Guide

### Prerequisites
- Python 3.12+ or 3.13
- `genlayer-test` package installed.

### Step 1: Start the Local Simulator
Start the simulator in a separate terminal window:
```powershell
C:\Users\LEGION\AppData\Local\Programs\Python\Python313\Scripts\glsim.exe --no-browser
```

### Step 2: Run the Automated Tests
From the root of this project, execute:
```powershell
C:\Users\LEGION\AppData\Local\Programs\Python\Python313\Scripts\gltest.exe
```
This will run all happy-path and edge-case unit tests against the local simulator.

---

## 🌐 Live Deployment & Worked Example

### Deployment Details
* **Contract Address**: `0xc6DA4e863D9262B76b958F833D8e77ffE5925038`
* **Network**: `studionet`

### Worked Example
Below is an illustrative worked example showing how to invoke the deployed primitive and its expected on-chain state upon validation consensus:

1. **Write Invocation**:
   * **Method**: `verify_credential`
   * **Arguments**:
     * `claim`: `"John Doe contributed to Linux kernel in 2024"`
     * `verification_urls`: `"https://github.com/torvalds/linux/commits?author=johndoe"`

2. **Expected Output (View Call)**:
   Calling `get_verification(verification_id="0")` returns the JSON-serialized `VerificationRecord` once validators achieve consensus:
   ```json
   {
     "id": "0",
     "claim": "John Doe contributed to Linux kernel in 2024",
     "evidence_urls": "https://github.com/torvalds/linux/commits?author=johndoe",
     "status": "VERIFIED",
     "evidence_strength": 95,
     "discrepancies": "None",
     "verifier": "0xe04D1525f7F7cbaF9eecdb6960b7F187a412D9eE"
   }
   ```

---

## 🎨 Studio Deployment & Builder Portal Submission

### 1. Deploy on GenLayer Studio
1. Open the [GenLayer Studio](https://studio.genlayer.com).
2. Connect your wallet (e.g. MetaMask) or use the Sandbox account.
3. Click "New File" and name it `CredentialVerifier.py`.
4. Copy the entire contents of [CredentialVerifier.py](contracts/CredentialVerifier.py) into the editor.
5. Click **Compile** to verify schema parsing and compilation are error-free.
6. Click **Deploy**. Use the default constructor (which requires no arguments).

### 2. Submit to the Builder Portal
1. Navigate to the **GenLayer Builder Portal** and go to the **Intelligent Contracts** track submission page.
2. Complete the form details:
   - **Name**: `CredentialVerifier`
   - **Track**: `Intelligent Contracts`
   - **Description**: `A decentralized credential verification primitive. It consumes user claims and proof URLs, downloads web content under consensus, and executes LLM-based logic to verify the claim's authenticity on-chain.`
   - **Source Code URL**: Your public GitHub repository.
   - **Deployment Address**: `0xc6DA4e863D9262B76b958F833D8e77ffE5925038` (studionet)
3. Submit the contribution!
