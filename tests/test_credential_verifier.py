import pytest
import json
from gltest import get_contract_factory
from gltest.assertions import tx_execution_succeeded, tx_execution_failed

@pytest.fixture
def contract(gl_client):
    factory = get_contract_factory(contract_file_path="CredentialVerifier.py")
    return factory.deploy()

def test_verify_credential_verified(contract, gl_client, accounts):
    gl_client.provider.make_request(method="sim_installMocks", params={
        "llm_mocks": {
            ".*": json.dumps({
                "status": "VERIFIED",
                "evidence_strength": 95,
                "discrepancies": "None"
            })
        },
        "web_mocks": {
            ".*": {
                "status": 200,
                "body": "MIT graduation record 2024: Alice Smith received BS in Computer Science."
            }
        }
    })

    acct = accounts[0]
    tx_receipt = contract.connect(acct).verify_credential(args=[
        "Alice Smith graduated MIT 2024",
        "https://mit.edu/alumni/alice-smith"
    ]).transact()

    assert tx_execution_succeeded(tx_receipt), f"Transaction failed: {tx_receipt}"

    # Verify storage record
    record_json = contract.get_verification(args=["0"]).call()
    record = json.loads(record_json)

    assert record["id"] == "0"
    assert record["claim"] == "Alice Smith graduated MIT 2024"
    assert record["evidence_urls"] == "https://mit.edu/alumni/alice-smith"
    assert record["status"] == "VERIFIED"
    assert record["evidence_strength"] == 95
    assert record["discrepancies"] == "None"
    assert len(record["verifier"]) > 0

    # Verify stats
    stats_json = contract.get_stats().call()
    stats = json.loads(stats_json)
    assert stats["total_verifications"] == 1
    assert stats["verified_count"] == 1
    assert stats["verification_rate"] == 100

def test_verify_credential_unverified(contract, gl_client, accounts):
    gl_client.provider.make_request(method="sim_installMocks", params={
        "llm_mocks": {
            ".*": json.dumps({
                "status": "UNVERIFIED",
                "evidence_strength": 10,
                "discrepancies": "No records match Alice Smith graduating from MIT in 2024."
            })
        },
        "web_mocks": {
            ".*": {
                "status": 200,
                "body": "MIT graduation registry has no records matching the requested query."
            }
        }
    })

    acct = accounts[0]
    tx_receipt = contract.connect(acct).verify_credential(args=[
        "Alice Smith graduated MIT 2024",
        "https://mit.edu/alumni/alice-smith"
    ]).transact()

    assert tx_execution_succeeded(tx_receipt), f"Transaction failed: {tx_receipt}"

    # Verify storage record
    record_json = contract.get_verification(args=["0"]).call()
    record = json.loads(record_json)

    assert record["id"] == "0"
    assert record["status"] == "UNVERIFIED"
    assert record["evidence_strength"] == 10
    assert "No records match" in record["discrepancies"]

    # Verify stats
    stats_json = contract.get_stats().call()
    stats = json.loads(stats_json)
    assert stats["total_verifications"] == 1
    assert stats["verified_count"] == 0
    assert stats["verification_rate"] == 0

def test_verify_credential_partially_verified(contract, gl_client, accounts):
    gl_client.provider.make_request(method="sim_installMocks", params={
        "llm_mocks": {
            ".*": json.dumps({
                "status": "PARTIALLY_VERIFIED",
                "evidence_strength": 50,
                "discrepancies": "Alice Smith graduated MIT in 2023, not 2024."
            })
        },
        "web_mocks": {
            ".*": {
                "status": 200,
                "body": "MIT degree listing: Alice Smith graduated with BS in CS in June 2023."
            }
        }
    })

    acct = accounts[0]
    tx_receipt = contract.connect(acct).verify_credential(args=[
        "Alice Smith graduated MIT 2024",
        "https://mit.edu/alumni/alice-smith"
    ]).transact()

    assert tx_execution_succeeded(tx_receipt), f"Transaction failed: {tx_receipt}"

    # Verify storage record
    record_json = contract.get_verification(args=["0"]).call()
    record = json.loads(record_json)

    assert record["id"] == "0"
    assert record["status"] == "PARTIALLY_VERIFIED"
    assert record["evidence_strength"] == 50
    assert "2023, not 2024" in record["discrepancies"]

def test_verify_empty_claim(contract, accounts):
    acct = accounts[0]
    tx_receipt = contract.connect(acct).verify_credential(args=[
        "",
        "https://mit.edu/alumni/alice-smith"
    ]).transact()
    assert tx_execution_failed(tx_receipt, match_std_err="claim must not be empty")

def test_verify_empty_urls(contract, accounts):
    acct = accounts[0]
    tx_receipt = contract.connect(acct).verify_credential(args=[
        "Alice Smith graduated MIT 2024",
        "   "
    ]).transact()
    assert tx_execution_failed(tx_receipt, match_std_err="verification_urls must not be empty")

def test_verify_no_valid_urls(contract, accounts):
    acct = accounts[0]
    tx_receipt = contract.connect(acct).verify_credential(args=[
        "Alice Smith graduated MIT 2024",
        "mit.edu/alumni/alice-smith,ftp://server/alice"
    ]).transact()
    assert tx_execution_failed(tx_receipt, match_std_err="no valid URLs found in verification_urls")

def test_get_verification_not_found(contract):
    with pytest.raises(Exception) as exc_info:
        contract.get_verification(args=["999"]).call()
    assert "verification not found" in str(exc_info.value)

def test_get_verifications_by_status(contract, gl_client, accounts):
    acct = accounts[0]

    # 1. verified
    gl_client.provider.make_request(method="sim_installMocks", params={
        "llm_mocks": {".*": json.dumps({"status": "VERIFIED", "evidence_strength": 90, "discrepancies": "None"})},
        "web_mocks": {".*": {"status": 200, "body": "Record 1"}},
    })
    tx1 = contract.connect(acct).verify_credential(args=["Claim 1", "https://url1.com"]).transact()
    assert tx_execution_succeeded(tx1)

    # 2. unverified
    gl_client.provider.make_request(method="sim_installMocks", params={
        "llm_mocks": {".*": json.dumps({"status": "UNVERIFIED", "evidence_strength": 10, "discrepancies": "Failed"})},
        "web_mocks": {".*": {"status": 200, "body": "Record 2"}},
    })
    tx2 = contract.connect(acct).verify_credential(args=["Claim 2", "https://url2.com"]).transact()
    assert tx_execution_succeeded(tx2)

    # 3. verified
    gl_client.provider.make_request(method="sim_installMocks", params={
        "llm_mocks": {".*": json.dumps({"status": "VERIFIED", "evidence_strength": 85, "discrepancies": "None"})},
        "web_mocks": {".*": {"status": 200, "body": "Record 3"}},
    })
    tx3 = contract.connect(acct).verify_credential(args=["Claim 3", "https://url3.com"]).transact()
    assert tx_execution_succeeded(tx3)

    verified_json = contract.get_verifications_by_status(args=["VERIFIED"]).call()
    verified_list = json.loads(verified_json)
    assert len(verified_list) == 2
    assert verified_list[0]["id"] == "0"
    assert verified_list[1]["id"] == "2"

    unverified_json = contract.get_verifications_by_status(args=["UNVERIFIED"]).call()
    unverified_list = json.loads(unverified_json)
    assert len(unverified_list) == 1
    assert unverified_list[0]["id"] == "1"

def test_get_all_verifications(contract, gl_client, accounts):
    acct = accounts[0]
    gl_client.provider.make_request(method="sim_installMocks", params={
        "llm_mocks": {".*": json.dumps({"status": "VERIFIED", "evidence_strength": 80, "discrepancies": "None"})},
        "web_mocks": {".*": {"status": 200, "body": "Record"}},
    })

    tx1 = contract.connect(acct).verify_credential(args=["Claim A", "https://a.com"]).transact()
    assert tx_execution_succeeded(tx1)
    tx2 = contract.connect(acct).verify_credential(args=["Claim B", "https://b.com"]).transact()
    assert tx_execution_succeeded(tx2)

    all_json = contract.get_all_verifications().call()
    all_list = json.loads(all_json)
    assert len(all_list) == 2
    assert all_list[0]["claim"] == "Claim A"
    assert all_list[1]["claim"] == "Claim B"
