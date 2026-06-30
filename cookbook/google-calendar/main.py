"""
Cookbook: Google Calendar — LangGraph 版
对应 PocketFlow: pocketflow-google-calendar/

CreateCalendarEvent → ListCalendarEvents (条件路由)
ListCalendars → END
使用 Google Calendar API 管理日程
"""

import os
from datetime import datetime, timedelta
from typing import TypedDict, List
from langgraph.graph import StateGraph, START, END
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from google.auth.transport.requests import Request
from googleapiclient.discovery import build
import pickle

SCOPES = ["https://www.googleapis.com/auth/calendar"]
TOKEN_FILE = "token.pickle"
CREDENTIALS_FILE = "credentials.json"


def get_calendar_service():
    """同 PocketFlow utils/google_calendar.py —— Google Auth"""
    creds = None
    if os.path.exists(TOKEN_FILE):
        with open(TOKEN_FILE, "rb") as token:
            creds = pickle.load(token)
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            flow = InstalledAppFlow.from_client_secrets_file(CREDENTIALS_FILE, SCOPES)
            creds = flow.run_local_server(port=0)
        with open(TOKEN_FILE, "wb") as token:
            pickle.dump(creds, token)
    return build("calendar", "v3", credentials=creds)


def create_event(summary, description, start_time, end_time):
    service = get_calendar_service()
    event = {
        "summary": summary,
        "description": description,
        "start": {"dateTime": start_time.isoformat(), "timeZone": "UTC"},
        "end": {"dateTime": end_time.isoformat(), "timeZone": "UTC"},
    }
    return service.events().insert(calendarId="primary", body=event).execute()


def list_events(days=7):
    service = get_calendar_service()
    now = datetime.utcnow()
    time_min = now.isoformat() + "Z"
    time_max = (now + timedelta(days=days)).isoformat() + "Z"
    events_result = service.events().list(
        calendarId="primary", timeMin=time_min, timeMax=time_max,
        singleEvents=True, orderBy="startTime",
    ).execute()
    return events_result.get("items", [])


def list_calendar_lists():
    service = get_calendar_service()
    return service.calendarList().list().execute().get("items", [])


# ========== State ==========


class State(TypedDict):
    event_summary: str
    event_description: str
    event_start_time: datetime
    event_end_time: datetime
    days_to_list: int
    last_created_event: dict | None
    calendar_events: List[dict]
    available_calendars: List[dict]
    error: str


def create_calendar_event_node(state: State) -> dict:
    """同 PocketFlow CreateCalendarEventNode"""
    try:
        event = create_event(
            summary=state["event_summary"],
            description=state["event_description"],
            start_time=state["event_start_time"],
            end_time=state["event_end_time"],
        )
        return {"last_created_event": event}
    except Exception as e:
        return {"error": str(e)}


def route_after_create(state: State) -> str:
    if state.get("error"):
        return "error"
    return "success"


def list_calendar_events_node(state: State) -> dict:
    """同 PocketFlow ListCalendarEventsNode"""
    try:
        events = list_events(days=state.get("days_to_list", 7))
        return {"calendar_events": events}
    except Exception as e:
        return {"error": str(e)}


def list_calendars_node(state: State) -> dict:
    """同 PocketFlow ListCalendarsNode"""
    try:
        calendars = list_calendar_lists()
        return {"available_calendars": calendars}
    except Exception as e:
        return {"error": str(e)}


def create_create_event_graph():
    graph = StateGraph(State)
    graph.add_node("create_event", create_calendar_event_node)
    graph.add_node("list_events", list_calendar_events_node)
    graph.add_edge(START, "create_event")
    graph.add_conditional_edges("create_event", route_after_create, {
        "success": "list_events", "error": END,
    })
    graph.add_edge("list_events", END)
    return graph.compile()


def create_list_calendars_graph():
    graph = StateGraph(State)
    graph.add_node("list_calendars", list_calendars_node)
    graph.add_edge(START, "list_calendars")
    graph.add_edge("list_calendars", END)
    return graph.compile()


if __name__ == "__main__":
    # 列出所有日历
    print("=== Listing your calendars ===")
    graph = create_list_calendars_graph()
    result = graph.invoke({
        "event_summary": "", "event_description": "",
        "event_start_time": datetime.now(), "event_end_time": datetime.now(),
        "days_to_list": 7, "last_created_event": None,
        "calendar_events": [], "available_calendars": [], "error": "",
    })
    if result.get("available_calendars"):
        for cal in result["available_calendars"]:
            print(f"- {cal.get('summary')}")

    # 创建示例事件
    print("\n=== Creating an example event ===")
    graph = create_create_event_graph()
    result = graph.invoke({
        "event_summary": "Example Meeting",
        "event_description": "An example meeting created by LangGraph",
        "event_start_time": datetime.now() + timedelta(days=1),
        "event_end_time": datetime.now() + timedelta(days=1, hours=1),
        "days_to_list": 7, "last_created_event": None,
        "calendar_events": [], "available_calendars": [], "error": "",
    })
    if result.get("last_created_event"):
        print("Event created successfully!")
        print(f"Event ID: {result['last_created_event']['id']}")
