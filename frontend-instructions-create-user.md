# Frontend Instructions: Create User API

## Endpoint Details

**URL:** `POST /api/v1/users`
**Authentication:** Required (Bearer token)
**Permission:** `user.create`

## Request Structure

### Headers
```javascript
{
  "Content-Type": "application/json",
  "Authorization": "Bearer <access_token>"
}
```

### Request Body Schema

```typescript
interface UserCreateRequest {
  // Required fields
  email: string;           // User's email (must be unique, validated format)
  first_name: string;      // First name (1-100 chars)
  last_name: string;       // Last name (1-100 chars)
  password: string;        // Password (8-128 chars, see validation rules)

  // Optional organizational assignments (many-to-many relationships)
  role_ids?: string[];     // Array of role UUIDs to assign
  department_ids?: string[]; // Array of department UUIDs to assign
  workspace_ids?: string[]; // Array of workspace UUIDs to add user to

  // Optional user details
  phone?: string;          // Phone number (max 20 chars)
  timezone?: string;       // Timezone (e.g., "America/New_York", "Asia/Kolkata")
  language?: string;       // Language preference (e.g., "en-US", "en-IN")
}
```

### Password Validation Rules
- Minimum 8 characters
- At least one uppercase letter
- At least one lowercase letter
- At least one digit
- Special characters recommended but not required

## Response Structure

### Success Response (201 Created)
```json
{
  "success": true,
  "message": "User created successfully",
  "data": {
    "user": {
      "id": "550e8400-e29b-41d4-a716-446655440000",
      "email": "john.doe@example.com",
      "first_name": "John",
      "last_name": "Doe",
      "full_name": "John Doe",
      "is_active": true,
      "created_at": "2024-01-20T10:30:00Z",
      "updated_at": "2024-01-20T10:30:00Z",
      "account_id": "account-uuid",
      "roles": [
        {
          "id": "role-uuid",
          "name": "Member",
          "description": "Standard member access"
        }
      ],
      "departments": [
        {
          "id": "dept-uuid",
          "name": "Engineering",
          "code": "ENG"
        }
      ],
      "workspaces": [
        {
          "id": "workspace-uuid",
          "name": "Main Workspace",
          "slug": "main-workspace"
        }
      ],
      "metadata": {
        "phone": "+1234567890",
        "timezone": "America/New_York",
        "language": "en-US"
      }
    },
    "temp_password": "GeneratedPassword123!" // Only returned if no password provided
  }
}
```

### Error Responses

#### 400 Bad Request - Validation Error
```json
{
  "success": false,
  "message": "Validation failed",
  "errors": [
    {
      "field": "email",
      "message": "Invalid email format"
    },
    {
      "field": "password",
      "message": "Password must contain at least one uppercase letter"
    }
  ]
}
```

#### 409 Conflict - Duplicate Email
```json
{
  "success": false,
  "message": "Email already registered",
  "error_code": "DUPLICATE_EMAIL",
  "field": "email"
}
```

#### 403 Forbidden - No Permission
```json
{
  "success": false,
  "message": "Insufficient permissions",
  "error_code": "INSUFFICIENT_PERMISSIONS"
}
```

#### 404 Not Found - Invalid Role/Department/Workspace
```json
{
  "success": false,
  "message": "Resource not found",
  "error_code": "NOT_FOUND",
  "details": "Role with ID xxx-xxx not found"
}
```

## Frontend Implementation Example

### React/TypeScript with Axios

```typescript
import axios from 'axios';

interface CreateUserData {
  email: string;
  first_name: string;
  last_name: string;
  password: string;
  role_ids?: string[];
  department_ids?: string[];
  workspace_ids?: string[];
  phone?: string;
  timezone?: string;
  language?: string;
}

interface CreateUserResponse {
  success: boolean;
  message: string;
  data: {
    user: {
      id: string;
      email: string;
      first_name: string;
      last_name: string;
      full_name: string;
      is_active: boolean;
      created_at: string;
      updated_at: string;
      account_id: string;
      roles: Array<{
        id: string;
        name: string;
        description: string;
      }>;
      departments: Array<{
        id: string;
        name: string;
        code: string;
      }>;
      workspaces: Array<{
        id: string;
        name: string;
        slug: string;
      }>;
      metadata?: {
        phone?: string;
        timezone?: string;
        language?: string;
      };
    };
    temp_password?: string;
  };
}

class UserService {
  private baseURL = process.env.REACT_APP_API_URL || 'http://localhost:8000/api/v1';

  async createUser(userData: CreateUserData): Promise<CreateUserResponse> {
    try {
      const response = await axios.post<CreateUserResponse>(
        `${this.baseURL}/users`,
        userData,
        {
          headers: {
            'Content-Type': 'application/json',
            'Authorization': `Bearer ${this.getAccessToken()}`
          }
        }
      );

      return response.data;
    } catch (error: any) {
      if (error.response) {
        // Handle specific error cases
        switch (error.response.status) {
          case 400:
            throw new Error(`Validation failed: ${error.response.data.message}`);
          case 403:
            throw new Error('You do not have permission to create users');
          case 409:
            throw new Error('A user with this email already exists');
          default:
            throw new Error(error.response.data.message || 'Failed to create user');
        }
      }
      throw new Error('Network error. Please try again.');
    }
  }

  private getAccessToken(): string {
    // Get from your auth state/storage
    return localStorage.getItem('access_token') || '';
  }
}

// Usage in React Component
const CreateUserForm: React.FC = () => {
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const userService = new UserService();

  const handleSubmit = async (formData: CreateUserData) => {
    setLoading(true);
    setError(null);

    try {
      const response = await userService.createUser(formData);

      // Handle success
      console.log('User created:', response.data.user);

      // If temp password was generated, show it to admin
      if (response.data.temp_password) {
        alert(`User created with temporary password: ${response.data.temp_password}`);
      }

      // Redirect or update UI
      // navigate('/users');
    } catch (err: any) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  // Form JSX here...
};
```

### Form Validation Example

```typescript
const validateUserForm = (data: CreateUserData): Record<string, string> => {
  const errors: Record<string, string> = {};

  // Email validation
  const emailRegex = /^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$/;
  if (!emailRegex.test(data.email)) {
    errors.email = 'Please enter a valid email address';
  }

  // Password validation
  if (data.password.length < 8) {
    errors.password = 'Password must be at least 8 characters';
  } else if (!/[A-Z]/.test(data.password)) {
    errors.password = 'Password must contain at least one uppercase letter';
  } else if (!/[a-z]/.test(data.password)) {
    errors.password = 'Password must contain at least one lowercase letter';
  } else if (!/[0-9]/.test(data.password)) {
    errors.password = 'Password must contain at least one digit';
  }

  // Name validation
  if (data.first_name.trim().length < 1) {
    errors.first_name = 'First name is required';
  }
  if (data.last_name.trim().length < 1) {
    errors.last_name = 'Last name is required';
  }

  // Phone validation (optional)
  if (data.phone && data.phone.length > 20) {
    errors.phone = 'Phone number must be 20 characters or less';
  }

  return errors;
};
```

## Important Notes

1. **Authentication**: User must be logged in with a valid access token
2. **Permissions**: User must have `user.create` permission (typically admins)
3. **Account Context**: The created user is automatically assigned to the current user's account
4. **Default Role**: If no roles specified, user gets the default "Member" role
5. **Password Generation**: If password is not provided, system generates a temporary password
6. **Email Uniqueness**: Email must be unique across the entire system
7. **Many-to-Many Relationships**: Users can belong to multiple roles, departments, and workspaces
8. **Metadata Storage**: Phone, timezone, and language are stored in user metadata field

## Testing with cURL

```bash
curl -X POST http://localhost:8000/api/v1/users \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer YOUR_ACCESS_TOKEN" \
  -d '{
    "email": "newuser@example.com",
    "first_name": "New",
    "last_name": "User",
    "password": "SecurePass123!",
    "role_ids": ["550e8400-e29b-41d4-a716-446655440001"],
    "department_ids": ["550e8400-e29b-41d4-a716-446655440002"],
    "workspace_ids": ["550e8400-e29b-41d4-a716-446655440003"],
    "phone": "+1234567890",
    "timezone": "America/New_York",
    "language": "en-US"
  }'
```

## Related Endpoints

- `GET /api/v1/users` - List all users
- `GET /api/v1/users/{id}` - Get specific user
- `PATCH /api/v1/users/{id}` - Update user
- `DELETE /api/v1/users/{id}` - Delete user
- `GET /api/v1/roles` - List available roles
- `GET /api/v1/departments` - List available departments
- `GET /api/v1/workspaces` - List available workspaces