"""Allow host data only on a native, loopback-bound dashboard."""
import os

import streamlit as st


def host_access():
    if os.getenv("NO_HOST_MONITOR") == "1":
        st.info("Host monitoring is disabled in this environment. Run the dashboard directly on your computer.")
    elif st.get_option("server.address") not in ("127.0.0.1", "::1", "localhost"):
        st.info("Restart the dashboard in local-only mode to see this computer.")
    elif st.context.ip_address not in (None, "127.0.0.1", "::1", "::ffff:127.0.0.1"):
        st.info("Open the dashboard on this computer at http://127.0.0.1:8501.")
        return False
    else:
        # Streamlit hides loopback peer addresses by returning None.
        return True
    st.code("python -m streamlit run dashboard.py --server.address 127.0.0.1")
    return False
