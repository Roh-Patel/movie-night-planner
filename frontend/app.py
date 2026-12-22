import streamlit as st
import httpx
import os

BACKEND_URL = os.getenv("BACKEND_URL", "http://localhost:8000")
RECOMMEND_URL = f"{BACKEND_URL}/recommend"
PROVIDERS_URL = f"{BACKEND_URL}/providers"
TMDB_IMAGE_BASE = "https://image.tmdb.org/t/p/w342"


def error_detail(e: httpx.HTTPStatusError) -> str:
    """The backend's own message if it sent one, otherwise just the status code."""
    try:
        return e.response.json()["detail"]
    except (ValueError, KeyError, TypeError):
        return f"the backend returned an error ({e.response.status_code})."


def title_line(movie: dict) -> str:
    return f"{movie['title']} ({movie['year']})" if movie.get("year") else movie["title"]


st.set_page_config(page_title="Movie Night Planner", page_icon="🎬")
st.title("🎬 Movie Night Planner")

@st.cache_data(ttl=86400)
def load_providers():
    resp = httpx.get(PROVIDERS_URL, timeout=10)
    resp.raise_for_status()
    return resp.json()

if "selected_services" not in st.session_state:
    st.session_state.selected_services = set()

with st.sidebar:
    st.subheader("Your streaming services")
    try:
        providers = load_providers()
    except httpx.HTTPError:
        providers = []
        st.error("Couldn't load streaming services from the backend.")

    cols = st.columns(3)
    for i, provider in enumerate(providers):
        name = provider["provider_name"]
        is_selected = name in st.session_state.selected_services
        with cols[i % 3]:
            with st.container(border=is_selected):
                st.image(f"{TMDB_IMAGE_BASE}{provider['logo_path']}", width='stretch')
                if st.button("✓" if is_selected else "Select", key=f"svc_{provider['provider_id']}", width='stretch'):
                    if is_selected:
                        st.session_state.selected_services.discard(name)
                    else:
                        st.session_state.selected_services.add(name)
                    st.rerun()

    st.caption("Leave empty to see everything available in GB.")

query = st.text_input(
    "What are you in the mood for?",
    placeholder="A lighthearted comedy for date night",
)

if st.button("Find something to watch", disabled=not query.strip()):
    with st.spinner("Thinking..."):
        try:
            response = httpx.post(
                RECOMMEND_URL,
                json={"query": query, "services": list(st.session_state.selected_services)},
                timeout=180,  # allows for the backend waiting out a rate limit
            )
            response.raise_for_status()
            result = response.json()
        except httpx.HTTPStatusError as e:
            st.error(f"Something went wrong: {error_detail(e)}")
            result = None
        except httpx.TimeoutException:
            st.error("That search took too long. Please try again, or try a broader request.")
            result = None
        except httpx.ConnectError:
            st.error("Can't reach the backend — is `uvicorn backend.main:app` running?")
            result = None
        except httpx.HTTPError:
            st.error("Lost the connection to the backend. Please try again.")
            result = None

    if result:
        if result.get("featured_movie"):
            fm = result["featured_movie"]
            st.subheader(f"🎬 {title_line(fm)}")
            col1, col2 = st.columns([1, 2])
            with col1:
                if fm.get("poster_path"):
                    st.image(f"{TMDB_IMAGE_BASE}{fm['poster_path']}", width='stretch')
            with col2:
                st.write(fm["overview"])
                st.caption("Available on: " + ", ".join(fm["services"]))
            st.divider()
        
        st.markdown(result["recommendation"])

        if result["broaden_log"]:
            with st.expander("Search was broadened to find matches"):
                for entry in result["broaden_log"]:
                    st.write(f"- {entry}")

        featured_id = (result.get("featured_movie") or {}).get("id")
        others = [m for m in result["candidates"] if m["id"] != featured_id]
        if others:
            st.divider()
            st.subheader("Other options considered")
        for movie in others:
            col1, col2 = st.columns([1, 3])
            with col1:
                if movie.get("poster_path"):
                    st.image(f"{TMDB_IMAGE_BASE}{movie['poster_path']}")
            with col2:
                st.markdown(f"**{title_line(movie)}** — {movie['rating']}/10")
                st.write(movie["overview"])
                st.caption("Available on: " + ", ".join(movie["services"]))

st.divider()
st.caption(
    "This product uses the TMDB API but is not endorsed or certified by TMDB.  \n"
    "Streaming availability data provided by [Watchmode](https://www.watchmode.com)."
)
