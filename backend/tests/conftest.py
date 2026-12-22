import os
import tempfile

os.environ.update(DATABASE_PATH=os.path.join(tempfile.mkdtemp(), "test.db"), SIM_PACING_MS="0", GROQ_RPM="0", GROQ_API_KEY="", ADAPTION_API_KEY="", AUDIT_SIGNING_KEY="")
