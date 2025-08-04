import requests

BACKEND_URL = "http://localhost:5001"  # Adjust if your backend runs elsewhere


def test_autofill_proposal():
    url = f"{BACKEND_URL}/autofill/proposal"
    payload = {
        "user_text": "We need to expand our data center to support new AI workloads.",
        "text_extracted_from_file": "The uploaded document describes a 10,000 sq ft expansion with advanced cooling.",
        "similar_examples": "",
        "temperature": 0.2,
        "model": "gpt-4o",
    }
    response = requests.post(url, json=payload)
    print("Status code:", response.status_code)
    print("Response:", response.json())
    assert response.status_code == 200
    suggestion = response.json().get("suggestion")
    assert suggestion is not None
    # Optionally, check for expected fields
    assert "Description" in suggestion or "raw" in suggestion


if __name__ == "__main__":
    test_autofill_proposal()
