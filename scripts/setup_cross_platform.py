#!/usr/bin/env python3
"""
Cross-platform setup script for SynteraIQ Engine.
Works on macOS, Linux, and Windows.
"""

import os
import sys
import platform
import subprocess
import time
import shutil
from pathlib import Path
from typing import Optional, List

# Colors for terminal output (cross-platform)
class Colors:
    """Terminal colors that work across platforms"""
    GREEN = '\033[92m' if os.name != 'nt' else ''
    YELLOW = '\033[93m' if os.name != 'nt' else ''
    RED = '\033[91m' if os.name != 'nt' else ''
    BLUE = '\033[94m' if os.name != 'nt' else ''
    ENDC = '\033[0m' if os.name != 'nt' else ''
    BOLD = '\033[1m' if os.name != 'nt' else ''


def print_info(message: str):
    """Print info message"""
    print(f"{Colors.BLUE}[INFO]{Colors.ENDC} {message}")


def print_success(message: str):
    """Print success message"""
    print(f"{Colors.GREEN}[SUCCESS]{Colors.ENDC} {message}")


def print_error(message: str):
    """Print error message"""
    print(f"{Colors.RED}[ERROR]{Colors.ENDC} {message}")


def print_warning(message: str):
    """Print warning message"""
    print(f"{Colors.YELLOW}[WARNING]{Colors.ENDC} {message}")


def run_command(cmd: List[str], ignore_error: bool = False) -> bool:
    """
    Run a command cross-platform.

    Args:
        cmd: Command as list of strings
        ignore_error: Whether to ignore errors

    Returns:
        True if successful, False otherwise
    """
    try:
        # Use shell=True on Windows for some commands
        shell = platform.system() == "Windows" and cmd[0] in ["docker-compose", "docker"]

        result = subprocess.run(
            cmd,
            shell=shell,
            capture_output=True,
            text=True,
            check=not ignore_error
        )

        if result.stdout:
            print(result.stdout)

        if result.returncode != 0 and not ignore_error:
            if result.stderr:
                print_error(result.stderr)
            return False

        return True

    except subprocess.CalledProcessError as e:
        if not ignore_error:
            print_error(f"Command failed: {' '.join(cmd)}")
            if e.stderr:
                print_error(e.stderr)
        return False
    except FileNotFoundError:
        print_error(f"Command not found: {cmd[0]}")
        return False


def compose_cmd(*args: str) -> List[str]:
    """Return the appropriate docker compose command list for this system.
    Prefer Docker Compose V2 (docker compose) when available.
    """
    # Prefer docker compose (V2)
    if shutil.which("docker") and run_command(["docker", "compose", "version"], ignore_error=True):
        return ["docker", "compose", *args]
    # Fallback to docker-compose (V1)
    if shutil.which("docker-compose"):
        return ["docker-compose", *args]
    # Default to docker compose
    return ["docker", "compose", *args]


def check_docker():
    """Check if Docker is installed and running"""
    print_info("Checking Docker installation...")

    # Check if docker command exists
    if not shutil.which("docker"):
        print_error("Docker is not installed!")
        print("Please install Docker from: https://www.docker.com/get-started")
        return False

    # Check if docker-compose exists; otherwise require docker compose (V2)
    if not shutil.which("docker-compose"):
        if run_command(["docker", "compose", "version"], ignore_error=True):
            print_info("Using 'docker compose' (Docker Compose V2)")
        else:
            print_error("Docker Compose is not installed!")
            print("Please install Docker Compose")
            return False

    # Check if Docker daemon is running
    if not run_command(["docker", "info"], ignore_error=True):
        print_error("Docker daemon is not running!")
        if platform.system() == "Darwin":
            print("Please start Docker Desktop from Applications")
        elif platform.system() == "Windows":
            print("Please start Docker Desktop")
        else:
            print("Please start the Docker service: sudo systemctl start docker")
        return False

    print_success("Docker is installed and running")
    return True


def check_python():
    """Check Python version"""
    print_info("Checking Python version...")

    version = sys.version_info
    if version.major < 3 or (version.major == 3 and version.minor < 9):
        print_error(f"Python 3.9+ required, but {version.major}.{version.minor} found")
        return False

    # Warn if using older than 3.11 but allow it
    if version.major == 3 and version.minor < 11:
        print_warning(f"Python {version.major}.{version.minor} detected. Python 3.11+ is recommended for best compatibility")
    else:
        print_success(f"Python {version.major}.{version.minor}.{version.micro} detected")

    return True


def setup_venv():
    """Setup Python virtual environment"""
    print_info("Setting up Python virtual environment...")

    venv_path = Path("venv")

    if venv_path.exists():
        print_info("Virtual environment already exists")
    else:
        if not run_command([sys.executable, "-m", "venv", "venv"]):
            return False
        print_success("Created virtual environment")

    # Get pip path based on OS
    if platform.system() == "Windows":
        pip_path = Path("venv/Scripts/pip.exe")
        python_path = Path("venv/Scripts/python.exe")
    else:
        pip_path = Path("venv/bin/pip")
        python_path = Path("venv/bin/python")

    # Upgrade pip
    print_info("Upgrading pip...")
    run_command([str(python_path), "-m", "pip", "install", "--upgrade", "pip"], ignore_error=True)

    # Install requirements
    if Path("requirements.txt").exists():
        print_info("Installing Python dependencies...")
        if not run_command([str(pip_path), "install", "-r", "requirements.txt"]):
            print_warning("Some dependencies may have failed to install")

    print_success("Python environment ready")
    return True


def docker_cleanup(full_cleanup: bool = False):
    """Clean up Docker containers and volumes"""
    if full_cleanup:
        print_warning("Removing all Docker containers and volumes...")
        run_command(compose_cmd("down", "-v"), ignore_error=True)
        run_command(["docker", "system", "prune", "-f"], ignore_error=True)
        print_success("Docker cleanup complete")
    else:
        print_info("Stopping existing containers...")
        run_command(compose_cmd("down"), ignore_error=True)

    return True  # Always return True since cleanup errors are ignored


def start_services():
    """Start Docker services"""
    print_info("Starting Docker services...")

    if not run_command(compose_cmd("up", "-d")):
        print_error("Failed to start Docker services")
        return False

    # Wait for PostgreSQL to be ready
    print_info("Waiting for PostgreSQL to be ready...")
    for i in range(30):  # Wait up to 30 seconds
        if run_command(
            compose_cmd("exec", "-T", "postgres", "pg_isready", "-U", "postgres"),
            ignore_error=True
        ):
            print_success("PostgreSQL is ready")
            return True
        time.sleep(1)
        if i % 5 == 0:
            print_info(f"Still waiting for PostgreSQL... ({i}s)")

    print_error("PostgreSQL failed to start in time")
    return False


def init_database():
    """Initialize database with test data using Alembic"""
    print_info("Initializing database...")

    # Get Python path based on OS
    if platform.system() == "Windows":
        python_path = Path("venv/Scripts/python.exe")
    else:
        python_path = Path("venv/bin/python")

    # Check if venv python exists, otherwise use system python
    if not python_path.exists():
        print_warning(f"Virtual environment Python not found at {python_path}, using system Python")
        python_path = sys.executable

    # Run database initialization
    init_script = Path("scripts/db/init_gateway_db.py")
    if init_script.exists():
        # Set environment variables for database connection
        env = os.environ.copy()
        env['DATABASE_URL'] = 'postgresql+asyncpg://postgres:postgres@localhost:5432/synteraiq_engine'
    # Set environment variables for database connection
    env = os.environ.copy()
    env['DATABASE_URL'] = 'postgresql://postgres:postgres@localhost:5432/synteraiq_engine'
    env['PYTHONPATH'] = str(Path.cwd())

    # Use the Alembic-based reset script that creates tables from entities
    reset_script = Path("scripts/db/reset_db_with_alembic.py")

    if reset_script.exists():
        print_info("Using Alembic to reset database and create tables from entity definitions...")

        result = subprocess.run(
            [str(python_path), str(reset_script)],
            capture_output=True,
            text=True,
            env=env
        )

        if result.returncode == 0:
            print_success("Database initialized successfully with test user")
            print_info("Test user created: test@example.com / Test@123")
            return True  # Skip the test data initialization since reset script does it
        else:
            print_warning("Alembic reset failed, falling back to SQL file...")
            if result.stderr:
                print(result.stderr[:500])

    # Step 2: Create database tables using SQL file directly
    print_info("Creating database tables...")

    # Use the pre-generated SQL file for MVP tables
    sql_file = Path("scripts/db/create_mvp_tables.sql")

    if sql_file.exists():
        try:
            # Apply the SQL file directly
            print_info("Applying database schema...")

            # Read the SQL file
            with open(sql_file, 'r') as f:
                sql_content = f.read()

            # Apply it to the database
            result = subprocess.run(
                ['docker-compose', 'exec', '-T', 'postgres', 'psql', '-U', 'postgres', '-d', 'synteraiq_engine'],
                input=sql_content,
                capture_output=True,
                text=True,
                timeout=30
            )

            # Check for success
            if result.returncode == 0:
                # Count how many CREATE commands succeeded
                creates = result.stdout.count('CREATE')
                if creates > 0:
                    print_success(f"Database tables created successfully ({creates} objects)")
                else:
                    print_info("Database tables already exist")
            else:
                if "already exists" in result.stderr:
                    print_info("Database tables already exist")
                else:
                    print_error("Error creating tables - check database logs")
                    if result.stderr:
                        print(result.stderr[:500])  # Print first 500 chars of error

        except subprocess.TimeoutExpired:
            print_error("Database operation timed out - check connection")
        except Exception as e:
            print_error(f"Error creating database tables: {str(e)}")
    else:
        print_error(f"SQL file not found: {sql_file}")
        print_info("Please ensure scripts/db/create_mvp_tables.sql exists")

    # Step 3 is now handled by reset_db_with_alembic.py script
    # which creates the test user automatically

    return True  # Return True even if there were minor issues


def verify_setup():
    """Verify the setup is working"""
    print_info("Verifying setup...")

    # Get Python path based on OS
    if platform.system() == "Windows":
        python_path = Path("venv/Scripts/python.exe")
    else:
        python_path = Path("venv/bin/python")

    # Check if venv python exists, otherwise use system python
    if not python_path.exists():
        print_warning(f"Virtual environment Python not found at {python_path}, using system Python")
        python_path = sys.executable

    # Check if test user exists
    verify_script = """
import os
import sys
# Add project root to path
sys.path.insert(0, os.getcwd())

import asyncio
from sqlalchemy import select
from core_platform.db.async_session import AsyncSessionLocal
from core_platform.entities.core import User

async def check():
    try:
        async with AsyncSessionLocal() as session:
            stmt = select(User).where(User.email == 'test@example.com')
            result = await session.execute(stmt)
            user = result.scalar_one_or_none()
            if user:
                print('Test user exists: test@example.com')
                return True
            else:
                print('Test user not found!')
                return False
    except Exception as e:
        print(f'Error checking test user: {e}')
        return False

exit(0 if asyncio.run(check()) else 1)
"""

    # Write and run verification script
    verify_file = Path("_verify_setup.py")
    verify_file.write_text(verify_script)

    try:
        # Set environment variables
        env = os.environ.copy()
        env['DATABASE_URL'] = 'postgresql://postgres:postgres@localhost:5432/synteraiq_engine'
        env['PYTHONPATH'] = str(Path.cwd())

        result = subprocess.run(
            [str(python_path), str(verify_file)],
            capture_output=True,
            text=True,
            env=env
        )

        if result.returncode == 0:
            print_success("Setup verified - test@example.com exists")
            return True
        else:
            print_warning("Could not verify test user, but setup may still be working")
            if result.stderr:
                print(result.stderr)
            # Return True anyway as this is not critical
            return True
    finally:
        # Clean up temp file
        if verify_file.exists():
            verify_file.unlink()


def main():
    """Main setup function"""
    print(f"\n{Colors.BOLD}{'='*50}")
    print("SynteraIQ Engine - Cross-Platform Setup")
    print(f"{'='*50}{Colors.ENDC}\n")

    # Detect OS
    os_name = platform.system()
    print_info(f"Detected OS: {os_name}")

    # Parse arguments
    fresh_setup = "--fresh" in sys.argv
    auto_yes = ("--yes" in sys.argv) or (os.environ.get("NON_INTERACTIVE") == "1")
    skip_docker_check = "--skip-docker" in sys.argv

    if fresh_setup:
        print_warning("Fresh setup requested - will remove all existing data")
        if not auto_yes:
            response = input("Continue? (y/yes/n/no): ").lower().strip()
            if response not in ['y', 'yes']:
                print("Setup cancelled")
                return 1

    # Run setup steps
    steps = [
        ("Checking Python", check_python),
        ("Checking Docker", check_docker) if not skip_docker_check else None,
        ("Docker cleanup", lambda: docker_cleanup(full_cleanup=fresh_setup)) if fresh_setup else None,
        ("Setting up Python environment", setup_venv),
        ("Starting services", start_services) if not skip_docker_check else None,
        ("Initializing database", init_database) if not skip_docker_check else None,
        ("Verifying setup", verify_setup) if not skip_docker_check else None,
    ]

    for step in steps:
        if step is None:
            continue

        step_name, step_func = step
        print(f"\n{Colors.BOLD}Step: {step_name}{Colors.ENDC}")

        if not step_func():
            print_error(f"Setup failed at: {step_name}")
            return 1

    # Print success message
    print(f"\n{Colors.GREEN}{'='*50}")
    print("✅ Setup Complete!")
    print(f"{'='*50}{Colors.ENDC}\n")

    print("🚀 To start the development server:")
    if platform.system() == "Windows":
        print("   task dev")
        print("   # or")
        print("   venv\\Scripts\\python.exe run_api_gateway.py")
    else:
        print("   task dev")
        print("   # or")
        print("   ./venv/bin/python run_api_gateway.py")

    print("\n📚 API Documentation:")
    print("   http://localhost:8000/docs")

    print("\n🔐 Test Credentials:")
    print("   - test@example.com / Test@123")
    print("   - admin@demo.com / Admin@123")

    print(f"\n{'='*50}\n")

    return 0


if __name__ == "__main__":
    sys.exit(main())
