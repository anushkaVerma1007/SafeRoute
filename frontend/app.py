import streamlit as st
import httpx
import json

# Configuration
BACKEND_URL = "http://localhost:8000/api/v1"

st.set_page_config(page_title="SafeRoute - Safety First", page_icon="🛡️")

def signup_page():
    st.header("Create your SafeRoute Account")
    with st.form("signup_form"):
        full_name = st.text_input("Full Name")
        email = st.text_input("Email")
        phone = st.text_input("Phone Number")
        password = st.text_input("Password", type="password")
        confirm_password = st.text_input("Confirm Password", type="password")
        submit = st.form_submit_button("Sign Up")
        
        if submit:
            if password != confirm_password:
                st.error("Passwords do not match")
                return
            
            try:
                response = httpx.post(
                    f"{BACKEND_URL}/users/register",
                    json={
                        "full_name": full_name,
                        "email": email,
                        "phone": phone,
                        "password": password
                    }
                )
                if response.status_code == 200:
                    st.success("Signup successful! Please log in.")
                    st.session_state.page = "login"
                    st.rerun()
                else:
                    st.error(f"Error: {response.json().get('detail', 'Signup failed')}")
            except Exception as e:
                st.error(f"Could not connect to backend: {str(e)}")

def login_page():
    st.header("Login to SafeRoute")
    with st.form("login_form"):
        email = st.text_input("Email")
        password = st.text_input("Password", type="password")
        submit = st.form_submit_button("Login")
        
        if submit:
            try:
                response = httpx.post(
                    f"{BACKEND_URL}/users/login",
                    json={"email": email, "password": password}
                )
                if response.status_code == 200:
                    token_data = response.json()
                    st.session_state.token = token_data["access_token"]
                    st.session_state.logged_in = True
                    st.success("Login successful!")
                    st.rerun()
                else:
                    st.error("Invalid email or password")
            except Exception as e:
                st.error(f"Could not connect to backend: {str(e)}")

def dashboard_page():
    st.header("Dashboard")
    st.write("Welcome to SafeRoute")
    
    # Placeholder for future dashboard components
    st.info("This is your dashboard. Soon you'll be able to see safe routes, manage emergency contacts, and more!")
    
    if st.sidebar.button("Logout"):
        st.session_state.logged_in = False
        st.session_state.token = None
        st.rerun()

def main():
    st.title("🛡️ SafeRoute")
    
    if "logged_in" not in st.session_state:
        st.session_state.logged_in = False
    
    if "page" not in st.session_state:
        st.session_state.page = "login"

    if st.session_state.logged_in:
        dashboard_page()
    else:
        # Sidebar for navigation
        page = st.sidebar.radio("Navigation", ["Login", "Sign Up"], index=0 if st.session_state.page == "login" else 1)
        
        if page == "Login":
            st.session_state.page = "login"
            login_page()
        else:
            st.session_state.page = "signup"
            signup_page()

if __name__ == "__main__":
    main()
