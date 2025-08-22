import os

import requests

BACKEND_URL = "http://localhost:5001"


def test_full_autofill():
    """Test the full autofill endpoint with file uploads."""
    url = f"{BACKEND_URL}/api/capex/autofill/full"

    # Test data - you can replace with actual files
    files = []
    data = {
        "user_notes": "We need to expand our data center infrastructure for AI workloads."
    }

    # If you have test files, you can add them here
    # files = [
    #     ('files', ('test.xlsx', open('test.xlsx', 'rb'), 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'))
    #     ('files', ('document.pdf', open('document.pdf', 'rb'), 'application/pdf'))
    # ]

    try:
        response = requests.post(url, files=files, data=data)
        print("Status code:", response.status_code)

        if response.status_code == 200:
            result = response.json()
            print("Response:", result)

            suggestion = result.get("suggestion", {})
            print("\nExtracted Fields:")
            for key, value in suggestion.items():
                if value:
                    print(f"  {key}: {value}")
        else:
            print("Error response:", response.text)

    except Exception as e:
        print(f"Test failed: {e}")


def test_full_autofill_with_sample_files():
    """Test with sample files if available."""
    url = f"{BACKEND_URL}/api/capex/autofill/full"

    # Check if sample files exist
    sample_files = []
    sample_dir = "assistants/capex"

    if os.path.exists(f"{sample_dir}/sample_aop_upload.xlsx"):
        sample_files.append(
            (
                "files",
                (
                    "sample_aop_upload.xlsx",
                    open(f"{sample_dir}/sample_aop_upload.xlsx", "rb"),
                    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                ),
            )
        )

    if sample_files:
        data = {"user_notes": "Process these AOP files for our annual planning."}

        try:
            response = requests.post(url, files=sample_files, data=data)
            print("Status code:", response.status_code)

            if response.status_code == 200:
                result = response.json()
                print("Response:", result)
            else:
                print("Error response:", response.text)

        except Exception as e:
            print(f"Test failed: {e}")
    else:
        print("No sample files found for testing")


if __name__ == "__main__":
    print("Testing Full Autofill Endpoint")
    print("=" * 40)

    print("\n1. Testing with user notes only:")
    test_full_autofill()

    print("\n2. Testing with sample files:")
    test_full_autofill_with_sample_files()
