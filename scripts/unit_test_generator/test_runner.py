import subprocess
from dataclasses import dataclass

@dataclass
class TestResult:
    passed: int
    failed: int
    errors: list
    output: str

class TestRunner:
    def run(self, test_file: str) -> TestResult:
        try:
            result = subprocess.run(
                ["pytest", test_file, "-v", "--tb=short"],
                capture_output=True,
                text=True,
                timeout=60
            )
            
            output = result.stdout + result.stderr
            
            # Parse output
            passed = output.count("PASSED")
            failed = output.count("FAILED")
            errors = []
            
            if "ERROR" in output:
                errors.append(output[output.find("ERROR"):])
            
            return TestResult(
                passed=passed,
                failed=failed,
                errors=errors,
                output=output
            )
        except subprocess.TimeoutExpired:
            return TestResult(passed=0, failed=0, errors=["Test execution timed out"], output="")
        except Exception as e:
            return TestResult(passed=0, failed=0, errors=[str(e)], output="")
