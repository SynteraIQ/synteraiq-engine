from chains.autofill_chain import get_autofill_chain

def generate_autofill_suggestion(user_input: str, similar_examples: str = "") -> dict:
    chain = get_autofill_chain()
    response = chain.run({
        "user_input": user_input,
        "similar_examples": similar_examples
    })
    return parse_output_fields(response)

def parse_output_fields(text: str) -> dict:
    lines = text.strip().splitlines()
    return {
        "description": lines[0].strip() if len(lines) > 0 else "",
        "cost_details": lines[1].strip() if len(lines) > 1 else "",
        "justification": lines[2].strip() if len(lines) > 2 else ""
    }
