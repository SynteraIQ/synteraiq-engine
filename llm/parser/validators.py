"""
Validators for Parsed Data
"""

from typing import Any, Dict, List, Optional, Union
import re
from datetime import datetime


class SchemaValidator:
    """Validate data against JSON Schema-like specifications"""
    
    def validate(self, data: Any, schema: Dict[str, Any]) -> Dict[str, Any]:
        """
        Validate data against schema
        
        Returns:
            Dict with 'valid' boolean and 'errors' list
        """
        errors = []
        self._validate_node(data, schema, errors, "")
        
        return {
            "valid": len(errors) == 0,
            "errors": errors
        }
    
    def _validate_node(
        self,
        data: Any,
        schema: Dict[str, Any],
        errors: List[str],
        path: str
    ):
        """Recursively validate a node"""
        # Check type
        if "type" in schema:
            if not self._check_type(data, schema["type"]):
                errors.append(f"{path}: Expected type {schema['type']}, got {type(data).__name__}")
                return
        
        # Check enum
        if "enum" in schema:
            if data not in schema["enum"]:
                errors.append(f"{path}: Value must be one of {schema['enum']}")
        
        # String validations
        if isinstance(data, str):
            if "minLength" in schema and len(data) < schema["minLength"]:
                errors.append(f"{path}: String length {len(data)} is less than minimum {schema['minLength']}")
            if "maxLength" in schema and len(data) > schema["maxLength"]:
                errors.append(f"{path}: String length {len(data)} exceeds maximum {schema['maxLength']}")
            if "pattern" in schema:
                if not re.match(schema["pattern"], data):
                    errors.append(f"{path}: String does not match pattern {schema['pattern']}")
        
        # Number validations
        if isinstance(data, (int, float)):
            if "minimum" in schema and data < schema["minimum"]:
                errors.append(f"{path}: Value {data} is less than minimum {schema['minimum']}")
            if "maximum" in schema and data > schema["maximum"]:
                errors.append(f"{path}: Value {data} exceeds maximum {schema['maximum']}")
            if "multipleOf" in schema and data % schema["multipleOf"] != 0:
                errors.append(f"{path}: Value {data} is not a multiple of {schema['multipleOf']}")
        
        # Array validations
        if isinstance(data, list):
            if "minItems" in schema and len(data) < schema["minItems"]:
                errors.append(f"{path}: Array length {len(data)} is less than minimum {schema['minItems']}")
            if "maxItems" in schema and len(data) > schema["maxItems"]:
                errors.append(f"{path}: Array length {len(data)} exceeds maximum {schema['maxItems']}")
            if "uniqueItems" in schema and schema["uniqueItems"]:
                if len(data) != len(set(map(str, data))):
                    errors.append(f"{path}: Array contains duplicate items")
            
            # Validate items
            if "items" in schema:
                for i, item in enumerate(data):
                    self._validate_node(item, schema["items"], errors, f"{path}[{i}]")
        
        # Object validations
        if isinstance(data, dict):
            # Check required properties
            if "required" in schema:
                for prop in schema["required"]:
                    if prop not in data:
                        errors.append(f"{path}: Missing required property '{prop}'")
            
            # Validate properties
            if "properties" in schema:
                for prop, prop_schema in schema["properties"].items():
                    if prop in data:
                        prop_path = f"{path}.{prop}" if path else prop
                        self._validate_node(data[prop], prop_schema, errors, prop_path)
            
            # Check additional properties
            if "additionalProperties" in schema:
                if schema["additionalProperties"] is False:
                    defined_props = set(schema.get("properties", {}).keys())
                    actual_props = set(data.keys())
                    extra_props = actual_props - defined_props
                    if extra_props:
                        errors.append(f"{path}: Unexpected properties: {extra_props}")
    
    def _check_type(self, data: Any, expected_type: Union[str, List[str]]) -> bool:
        """Check if data matches expected type"""
        if isinstance(expected_type, list):
            return any(self._check_type(data, t) for t in expected_type)
        
        type_map = {
            "null": type(None),
            "boolean": bool,
            "integer": int,
            "number": (int, float),
            "string": str,
            "array": list,
            "object": dict
        }
        
        expected = type_map.get(expected_type)
        if expected:
            return isinstance(data, expected)
        
        return False


class DataValidator:
    """Validate common data formats and patterns"""
    
    @staticmethod
    def validate_email(email: str) -> bool:
        """Validate email address"""
        pattern = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'
        return bool(re.match(pattern, email))
    
    @staticmethod
    def validate_url(url: str) -> bool:
        """Validate URL"""
        pattern = r'^https?://[^\s/$.?#].[^\s]*$'
        return bool(re.match(pattern, url))
    
    @staticmethod
    def validate_date(date_str: str, format: str = "%Y-%m-%d") -> bool:
        """Validate date string"""
        try:
            datetime.strptime(date_str, format)
            return True
        except ValueError:
            return False
    
    @staticmethod
    def validate_phone(phone: str, country: str = "US") -> bool:
        """Validate phone number"""
        patterns = {
            "US": r'^\+?1?\d{10}$|^\(\d{3}\)\s?\d{3}-?\d{4}$',
            "UK": r'^\+?44\d{10}$|^0\d{10}$',
            "IN": r'^\+?91\d{10}$|^[6-9]\d{9}$',
        }
        
        pattern = patterns.get(country, patterns["US"])
        phone_digits = re.sub(r'\D', '', phone)
        return bool(re.match(pattern, phone)) or bool(re.match(pattern, phone_digits))
    
    @staticmethod
    def validate_uuid(uuid_str: str) -> bool:
        """Validate UUID"""
        pattern = r'^[0-9a-f]{8}-[0-9a-f]{4}-[1-5][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$'
        return bool(re.match(pattern, uuid_str.lower()))
    
    @staticmethod
    def validate_json_pointer(pointer: str) -> bool:
        """Validate JSON Pointer (RFC 6901)"""
        if not pointer:
            return True  # Empty string is valid (root)
        if not pointer.startswith("/"):
            return False
        
        # Check each token
        tokens = pointer[1:].split("/")
        for token in tokens:
            # Check for escaped characters
            if "~" in token:
                if not re.match(r'^[^~]*(?:~[01])*[^~]*$', token):
                    return False
        
        return True
    
    @staticmethod
    def validate_semantic_version(version: str) -> bool:
        """Validate semantic version (e.g., 1.2.3)"""
        pattern = r'^(\d+)\.(\d+)\.(\d+)(?:-([0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*))?(?:\+([0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*))?$'
        return bool(re.match(pattern, version))
    
    @staticmethod
    def validate_credit_card(number: str) -> Dict[str, Any]:
        """Validate credit card number using Luhn algorithm"""
        # Remove spaces and hyphens
        number = re.sub(r'\D', '', number)
        
        if not number:
            return {"valid": False, "error": "Empty number"}
        
        # Check length
        if len(number) < 13 or len(number) > 19:
            return {"valid": False, "error": "Invalid length"}
        
        # Luhn algorithm
        def luhn_check(card_number):
            digits = [int(d) for d in card_number]
            checksum = 0
            
            for i in range(len(digits) - 2, -1, -2):
                digits[i] *= 2
                if digits[i] > 9:
                    digits[i] -= 9
            
            return sum(digits) % 10 == 0
        
        if not luhn_check(number):
            return {"valid": False, "error": "Failed Luhn check"}
        
        # Identify card type
        card_type = "Unknown"
        if number[0] == "4":
            card_type = "Visa"
        elif number[:2] in ["51", "52", "53", "54", "55"]:
            card_type = "MasterCard"
        elif number[:4] in ["3400", "3700"]:
            card_type = "American Express"
        elif number[:4] == "6011":
            card_type = "Discover"
        
        return {
            "valid": True,
            "card_type": card_type,
            "masked": f"****-****-****-{number[-4:]}"
        }
    
    @staticmethod
    def validate_iban(iban: str) -> bool:
        """Validate International Bank Account Number"""
        # Remove spaces and convert to uppercase
        iban = iban.replace(" ", "").upper()
        
        # Check length (varies by country)
        if len(iban) < 15 or len(iban) > 34:
            return False
        
        # Check country code
        if not re.match(r'^[A-Z]{2}', iban):
            return False
        
        # Move first 4 chars to end
        rearranged = iban[4:] + iban[:4]
        
        # Replace letters with numbers (A=10, B=11, ..., Z=35)
        numeric = ""
        for char in rearranged:
            if char.isdigit():
                numeric += char
            else:
                numeric += str(ord(char) - ord('A') + 10)
        
        # Check mod 97
        return int(numeric) % 97 == 1