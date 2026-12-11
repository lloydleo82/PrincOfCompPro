"""
Analytics Work Request Management System
----------------------------------------
A console-based Python application for capturing, assigning, tracking and
summarising analytics work requests. Data is stored in a local JSON file.

Classes
    User            - base class holding a person's name and email address
    Analyst(User)   - an analyst who can be assigned work (adds a speciality)
    WorkRequest    - a single analytics work request
    RequestManager - owns the collection of requests and analysts, handles
                     searching, status updates, summaries and JSON storage
"""

import json
import os
import sys
from datetime import date, datetime

# ---------------------------------------------------------------------------
# Console theme (approximate brand palette: deep blue, cerulean, red accent,
# near-black text). Colour is switched off automatically when output is not a
# terminal, or when the NO_COLOR environment variable is set.
# ---------------------------------------------------------------------------
BRAND_BLUE = (0, 73, 113)
BRAND_CERULEAN = (0, 133, 191)
BRAND_RED = (227, 52, 50)
BRAND_INK = (29, 29, 27)
BRAND_GREY = (59, 53, 50)


def _enable_terminal_colour():
    """Enable ANSI escape handling on Windows consoles; return True if colour is usable."""
    if "NO_COLOR" in os.environ or not sys.stdout.isatty():
        return False
    if os.name == "nt":
        os.system("")  # switches the Windows console into VT mode
    return True


USE_COLOR = _enable_terminal_colour()


def paint(text, rgb, bold=False):
    """Wrap text in a 24-bit ANSI colour code (plain text if colour is off)."""
    if not USE_COLOR:
        return text
    weight = "1;" if bold else ""
    r, g, b = rgb
    return f"\033[{weight}38;2;{r};{g};{b}m{text}\033[0m"


def heading(text):
    return paint(text, BRAND_BLUE, bold=True)


def error_text(text):
    return paint(text, BRAND_RED, bold=True)


def success_text(text):
    return paint(text, BRAND_CERULEAN, bold=True)


def muted_text(text):
    return paint(text, BRAND_GREY)


def print_banner():
    """Top-of-screen banner: solid brand-blue bar with a red accent line."""
    width = 66
    title = "ANALYTICS WORK REQUEST MANAGEMENT"
    subtitle = "Capture, assign, track and report analytics requests"
    if USE_COLOR:
        print(f"\033[1;97;48;2;0;73;113m{(' ' + title):<{width}}\033[0m")
        print(f"\033[48;2;0;73;113;38;2;200;225;240m{(' ' + subtitle):<{width}}\033[0m")
        print(paint("━" * width, BRAND_RED))
    else:
        print("=" * width)
        print(" " + title)
        print(" " + subtitle)
        print("=" * width)

# ---------------------------------------------------------------------------
# Defined values (Section 3.4 of the report)
# ---------------------------------------------------------------------------
PRIORITIES = ["Low", "Medium", "High", "Critical"]
STATUSES = ["New", "Assigned", "In Progress", "On Hold", "Completed"]
REQUEST_TYPES = [
    "Report",
    "Data Investigation",
    "Report Change",
    "Automation",
    "Business Analysis",
]
DATE_FORMAT = "%Y-%m-%d"
ID_PREFIX = "AR-"


def get_data_file_path():
    """Return the JSON data file path, next to the script or packaged .exe."""
    if getattr(sys, "frozen", False):
        base_dir = os.path.dirname(sys.executable)
    else:
        base_dir = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(base_dir, "analytics_requests.json")


# ---------------------------------------------------------------------------
# Validation helpers
# ---------------------------------------------------------------------------
class ValidationError(ValueError):
    """Raised when user-supplied data fails validation."""


def require_text(value, field_name):
    """Ensure a value is a non-empty string and return it stripped."""
    text = (value or "").strip()
    if not text:
        raise ValidationError(f"{field_name} is required and cannot be empty.")
    return text


def validate_email(email):
    """Basic email check: one '@' with text either side and a dot in the domain."""
    email = require_text(email, "Email address")
    local, sep, domain = email.partition("@")
    if not sep or not local or "." not in domain or domain.startswith(".") \
            or domain.endswith("."):
        raise ValidationError(
            "Email address must look like name@example.com."
        )
    return email


def parse_due_date(text):
    """Parse a YYYY-MM-DD string into a date object."""
    text = require_text(text, "Due date")
    try:
        return datetime.strptime(text, DATE_FORMAT).date()
    except ValueError:
        raise ValidationError("Invalid date. Please use the format YYYY-MM-DD.")


def choose_from_list(value, options, field_name):
    """Return the option matching value (case-insensitive) or raise an error."""
    text = require_text(value, field_name)
    for option in options:
        if option.lower() == text.lower():
            return option
    raise ValidationError(
        f"{field_name} must be one of: {', '.join(options)}."
    )


# ---------------------------------------------------------------------------
# User (base class) and Analyst (child class)
# ---------------------------------------------------------------------------
class User:
    """A person known to the system. Holds name and email (encapsulated)."""

    def __init__(self, name, email):
        self._name = require_text(name, "Name")
        self._email = validate_email(email)

    @property
    def name(self):
        return self._name

    @property
    def email(self):
        return self._email

    def update_email(self, email):
        """Validate and replace the email address."""
        self._email = validate_email(email)

    def get_details(self):
        """Return a description of the user. Overridden by subclasses."""
        return f"Name: {self._name} | Email: {self._email}"

    def to_dict(self):
        return {"name": self._name, "email": self._email}

    def __str__(self):
        return self.get_details()


class Analyst(User):
    """An analyst who can be assigned work requests. Inherits from User."""

    def __init__(self, name, email, speciality):
        super().__init__(name, email)
        self._speciality = require_text(speciality, "Speciality")

    @property
    def speciality(self):
        return self._speciality

    def update_speciality(self, speciality):
        """Validate and replace the speciality."""
        self._speciality = require_text(speciality, "Speciality")

    def get_details(self):
        """Overrides User.get_details() to include the speciality (polymorphism)."""
        return (f"Name: {self.name} | Email: {self.email} | "
                f"Speciality: {self._speciality}")

    def to_dict(self):
        data = super().to_dict()
        data["speciality"] = self._speciality
        return data


# ---------------------------------------------------------------------------
# WorkRequest
# ---------------------------------------------------------------------------
class WorkRequest:
    """A single analytics work request and the operations that act on it."""

    def __init__(self, request_id, title, description, requester,
                 request_type, priority, due_date, status="New",
                 assigned_analyst=None, date_created=None):
        self._request_id = request_id
        self.title = require_text(title, "Title")
        self.description = require_text(description, "Description")
        self.requester = require_text(requester, "Requester")
        self.request_type = choose_from_list(request_type, REQUEST_TYPES,
                                             "Request type")
        self.priority = choose_from_list(priority, PRIORITIES, "Priority")
        self.due_date = due_date
        self._status = choose_from_list(status, STATUSES, "Status")
        self._assigned_analyst = assigned_analyst
        self.date_created = date_created or date.today()

    @property
    def request_id(self):
        return self._request_id

    @property
    def status(self):
        return self._status

    @property
    def assigned_analyst(self):
        return self._assigned_analyst

    def assign_analyst(self, analyst_name):
        """Link an analyst to this request; moves status to Assigned if New."""
        self._assigned_analyst = require_text(analyst_name, "Analyst name")
        if self._status == "New":
            self._status = "Assigned"

    def update_status(self, new_status):
        """Change the status to one of the defined STATUSES."""
        self._status = choose_from_list(new_status, STATUSES, "Status")

    def is_overdue(self, today=None):
        """True if the request is not completed and its due date has passed."""
        today = today or date.today()
        return self._status != "Completed" and self.due_date < today

    def get_details(self):
        analyst = self._assigned_analyst or "Unassigned"
        return (
            f"ID: {self._request_id}\n"
            f"  Title:       {self.title}\n"
            f"  Description: {self.description}\n"
            f"  Requester:   {self.requester}\n"
            f"  Type:        {self.request_type}\n"
            f"  Priority:    {self.priority}\n"
            f"  Due date:    {self.due_date.strftime(DATE_FORMAT)}\n"
            f"  Status:      {self._status}\n"
            f"  Analyst:     {analyst}\n"
            f"  Created:     {self.date_created.strftime(DATE_FORMAT)}"
        )

    def to_dict(self):
        return {
            "request_id": self._request_id,
            "title": self.title,
            "description": self.description,
            "requester": self.requester,
            "request_type": self.request_type,
            "priority": self.priority,
            "due_date": self.due_date.strftime(DATE_FORMAT),
            "status": self._status,
            "assigned_analyst": self._assigned_analyst,
            "date_created": self.date_created.strftime(DATE_FORMAT),
        }

    @classmethod
    def from_dict(cls, data):
        return cls(
            request_id=data["request_id"],
            title=data["title"],
            description=data["description"],
            requester=data["requester"],
            request_type=data["request_type"],
            priority=data["priority"],
            due_date=datetime.strptime(data["due_date"], DATE_FORMAT).date(),
            status=data["status"],
            assigned_analyst=data.get("assigned_analyst"),
            date_created=datetime.strptime(data["date_created"],
                                           DATE_FORMAT).date(),
        )


# ---------------------------------------------------------------------------
# RequestManager
# ---------------------------------------------------------------------------
class RequestManager:
    """Manages all requests and analysts and handles JSON persistence."""

    def __init__(self, data_file=None):
        self.data_file = data_file or get_data_file_path()
        self._requests = {}   # request_id -> WorkRequest
        self._analysts = {}   # name (lower) -> Analyst

    # -- ID generation ------------------------------------------------------
    def _next_request_id(self):
        """Generate the next sequential ID, e.g. AR-0001, AR-0002 ..."""
        highest = 0
        for request_id in self._requests:
            try:
                highest = max(highest, int(request_id[len(ID_PREFIX):]))
            except ValueError:
                continue
        return f"{ID_PREFIX}{highest + 1:04d}"

    # -- Requests -----------------------------------------------------------
    def create_request(self, title, description, requester, request_type,
                       priority, due_date_text):
        """Validate inputs, create a WorkRequest, store it and save."""
        due_date = parse_due_date(due_date_text)
        request = WorkRequest(
            request_id=self._next_request_id(),
            title=title,
            description=description,
            requester=requester,
            request_type=request_type,
            priority=priority,
            due_date=due_date,
        )
        self._requests[request.request_id] = request
        self.save()
        return request

    def get_request(self, request_id):
        """Return the request with this ID, or raise ValidationError."""
        key = (request_id or "").strip().upper()
        if key not in self._requests:
            raise ValidationError(f"No request found with ID '{request_id}'.")
        return self._requests[key]

    def all_requests(self):
        return sorted(self._requests.values(), key=lambda r: r.request_id)

    def search_requests(self, keyword):
        """Return requests whose ID, title, requester, analyst or status match."""
        term = require_text(keyword, "Search term").lower()
        results = []
        for request in self.all_requests():
            fields = [
                request.request_id, request.title, request.requester,
                request.request_type, request.priority, request.status,
                request.assigned_analyst or "",
            ]
            if any(term in str(field).lower() for field in fields):
                results.append(request)
        return results

    # -- Analysts -----------------------------------------------------------
    def add_analyst(self, name, email, speciality):
        """Create an analyst. Names must be unique (case-insensitive)."""
        key = require_text(name, "Name").lower()
        if key in self._analysts:
            raise ValidationError(f"An analyst named '{name}' already exists.")
        analyst = Analyst(name, email, speciality)
        self._analysts[key] = analyst
        self.save()
        return analyst

    def update_analyst(self, name, email=None, speciality=None):
        """Change an existing analyst's email and/or speciality. Name is the key and is unchanged."""
        analyst = self.get_analyst(name)
        if analyst is None:
            raise ValidationError(f"No analyst named '{name}'.")
        if email is not None:
            analyst.update_email(email)
        if speciality is not None:
            analyst.update_speciality(speciality)
        self.save()
        return analyst

    def get_analyst(self, name):
        return self._analysts.get((name or "").strip().lower())

    def all_analysts(self):
        return sorted(self._analysts.values(), key=lambda a: a.name)

    def assign_analyst(self, request_id, analyst_name):
        """Link an existing analyst to an existing request."""
        request = self.get_request(request_id)
        analyst = self.get_analyst(analyst_name)
        if analyst is None:
            raise ValidationError(
                f"Analyst '{analyst_name}' does not exist. Add the analyst first."
            )
        request.assign_analyst(analyst.name)
        self.save()
        return request

    def update_status(self, request_id, new_status):
        request = self.get_request(request_id)
        request.update_status(new_status)
        self.save()
        return request

    # -- Reporting ----------------------------------------------------------
    def summary(self):
        """Return a dict of status -> count, including zero counts."""
        counts = {status: 0 for status in STATUSES}
        for request in self._requests.values():
            counts[request.status] += 1
        return counts

    def overdue_requests(self):
        return [r for r in self.all_requests() if r.is_overdue()]

    # -- Persistence (JSON) -------------------------------------------------
    def save(self):
        """Write all requests and analysts to the JSON file."""
        data = {
            "requests": [r.to_dict() for r in self.all_requests()],
            "analysts": [a.to_dict() for a in self.all_analysts()],
        }
        try:
            with open(self.data_file, "w", encoding="utf-8") as handle:
                json.dump(data, handle, indent=2)
        except OSError as error:
            raise OSError(f"Could not save data to '{self.data_file}': {error}")

    def load(self):
        """Load data from the JSON file if it exists. Returns a status message."""
        if not os.path.exists(self.data_file):
            return "No saved data found. Starting with an empty list."
        try:
            with open(self.data_file, "r", encoding="utf-8") as handle:
                data = json.load(handle)
            self._requests = {}
            self._analysts = {}
            for item in data.get("analysts", []):
                analyst = Analyst(item["name"], item["email"],
                                  item["speciality"])
                self._analysts[analyst.name.lower()] = analyst
            for item in data.get("requests", []):
                request = WorkRequest.from_dict(item)
                self._requests[request.request_id] = request
            return (f"Loaded {len(self._requests)} request(s) and "
                    f"{len(self._analysts)} analyst(s).")
        except (json.JSONDecodeError, KeyError, ValueError, TypeError) as error:
            backup = self.data_file + ".corrupt.bak"
            try:
                os.replace(self.data_file, backup)
                note = f"The old file was moved to '{backup}'."
            except OSError:
                note = "The old file could not be moved aside."
            self._requests = {}
            self._analysts = {}
            return (f"Warning: saved data is corrupted ({error}). "
                    f"Starting empty. {note}")


# ---------------------------------------------------------------------------
# Console interface
# ---------------------------------------------------------------------------
def prompt(message, input_func=input):
    return input_func(message).strip()


def prompt_choice(message, options, input_func=input):
    """Show a numbered list and keep asking until a valid option is chosen."""
    print(message)
    for index, option in enumerate(options, start=1):
        print(f"  {index}. {option}")
    while True:
        answer = prompt("Enter number: ", input_func)
        if answer.isdigit() and 1 <= int(answer) <= len(options):
            return options[int(answer) - 1]
        print("Invalid choice. Please enter a number from the list.")


def ask_until_valid(label, parser, input_func=input):
    """Repeat a prompt until parser() succeeds; parser receives the answer."""
    while True:
        try:
            return parser(prompt(label, input_func))
        except ValidationError as error:
            print(f"Error: {error}")


def print_request_table(requests):
    if not requests:
        print("No requests to display.")
        return
    print("\n" + paint(f"{'ID':<9}{'Priority':<10}{'Status':<13}{'Due':<12}"
                        f"{'Analyst':<16}Title", BRAND_BLUE, bold=True))
    print(muted_text("-" * 80))
    for r in requests:
        flag = " (OVERDUE)" if r.is_overdue() else ""
        print(f"{r.request_id:<9}{r.priority:<10}{r.status:<13}"
              f"{r.due_date.strftime(DATE_FORMAT):<12}"
              f"{(r.assigned_analyst or 'Unassigned'):<16}{r.title}{flag}")
    print()


def create_request_flow(manager, input_func=input):
    print("\n" + heading("CREATE A NEW WORK REQUEST"))
    title = ask_until_valid("Title: ", lambda v: require_text(v, "Title"),
                            input_func)
    description = ask_until_valid(
        "Description: ", lambda v: require_text(v, "Description"), input_func)
    requester = ask_until_valid(
        "Requester: ", lambda v: require_text(v, "Requester"), input_func)
    request_type = prompt_choice("Request type:", REQUEST_TYPES, input_func)
    priority = prompt_choice("Priority:", PRIORITIES, input_func)
    due = ask_until_valid("Due date (YYYY-MM-DD): ",
                          lambda v: parse_due_date(v).strftime(DATE_FORMAT),
                          input_func)
    try:
        request = manager.create_request(title, description, requester,
                                         request_type, priority, due)
        print(success_text(f"Request created with ID {request.request_id}.") + "\n")
    except ValidationError as error:
        print(error_text(f"Error: {error}") + "\n")


def assign_analyst_flow(manager, input_func=input):
    print("\n" + heading("ASSIGN AN ANALYST"))
    request_id = ask_until_valid(
        "Request ID: ", lambda v: manager.get_request(v).request_id, input_func)
    analysts = manager.all_analysts()
    print("Existing analysts:")
    if analysts:
        for analyst in analysts:
            print(f"  - {analyst.get_details()}")
    else:
        print("  (none yet)")
    name = prompt("Analyst name (existing or new): ", input_func)
    if manager.get_analyst(name) is None:
        print(f"'{name}' is a new analyst. Please add their details.")
        try:
            email = ask_until_valid("Email address: ", validate_email,
                                    input_func)
            speciality = ask_until_valid(
                "Speciality: ", lambda v: require_text(v, "Speciality"),
                input_func)
            manager.add_analyst(name, email, speciality)
        except ValidationError as error:
            print(error_text(f"Error: {error}") + "\n")
            return
    try:
        request = manager.assign_analyst(request_id, name)
        print(f"{request.assigned_analyst} assigned to {request.request_id}.\n")
    except ValidationError as error:
        print(error_text(f"Error: {error}") + "\n")


def update_status_flow(manager, input_func=input):
    print("\n" + heading("UPDATE REQUEST STATUS"))
    request_id = ask_until_valid(
        "Request ID: ", lambda v: manager.get_request(v).request_id, input_func)
    new_status = prompt_choice("New status:", STATUSES, input_func)
    try:
        request = manager.update_status(request_id, new_status)
        print(f"Status of {request.request_id} is now {request.status}.\n")
    except ValidationError as error:
        print(error_text(f"Error: {error}") + "\n")


def search_flow(manager, input_func=input):
    print("\n" + heading("SEARCH REQUESTS"))
    keyword = ask_until_valid(
        "Search term (ID, title, requester, analyst, status...): ",
        lambda v: require_text(v, "Search term"), input_func)
    print_request_table(manager.search_requests(keyword))


def summary_flow(manager):
    print("\n" + heading("REQUEST SUMMARY BY STATUS"))
    counts = manager.summary()
    total = sum(counts.values())
    for status in STATUSES:
        print(f"  {status:<12}: {counts[status]}")
    print(f"  {'Total':<12}: {total}")
    overdue = manager.overdue_requests()
    print(f"  Overdue (not completed, past due): {len(overdue)}\n")


def view_request_flow(manager, input_func=input):
    print_request_table(manager.all_requests())
    detail_id = prompt("Enter a Request ID to see full details, or press "
                       "Enter to continue: ", input_func)
    if detail_id:
        try:
            print(manager.get_request(detail_id).get_details() + "\n")
        except ValidationError as error:
            print(error_text(f"Error: {error}") + "\n")


def edit_analyst_flow(manager, input_func=input):
    print("\n" + heading("EDIT AN ANALYST"))
    analysts = manager.all_analysts()
    if not analysts:
        print(error_text("No analysts are loaded yet. Assign an analyst to a request first.") + "\n")
        return
    print("Analysts:")
    for analyst in analysts:
        print(f"  - {analyst.get_details()}")
    def existing_analyst_name(value):
        found = manager.get_analyst(require_text(value, "Analyst name"))
        if found is None:
            raise ValidationError(f"No analyst named '{value}'.")
        return found.name

    try:
        name = ask_until_valid("Analyst name to edit: ", existing_analyst_name, input_func)
        analyst = manager.get_analyst(name)
        print(f"Editing: {analyst.get_details()}")
        print(muted_text("Press Enter on any field to keep the current value."))
        new_email = prompt(f"New email [{analyst.email}]: ", input_func)
        new_speciality = prompt(f"New speciality [{analyst.speciality}]: ", input_func)
        manager.update_analyst(name, email=new_email or None,
                               speciality=new_speciality or None)
        print(success_text(f"Analyst {analyst.name} updated.") + "\n")
    except ValidationError as error:
        print(error_text(f"Error: {error}") + "\n")


def main_menu(manager, input_func=input):
    options = [
        "Create a new request",
        "View all requests",
        "Assign an analyst",
        "Update request status",
        "Search for a request",
        "View request summary",
        "Edit an analyst",
        "Save requests",
        "Exit",
    ]
    exit_choice = str(len(options))
    while True:
        print()
        print_banner()
        print()
        for number, option in enumerate(options, start=1):
            badge = paint(f"{number}", BRAND_RED if str(number) == exit_choice else BRAND_BLUE, bold=True)
            print(f"  {badge}  {option}")
        print()
        choice = prompt(paint(f"Select an option (1-{len(options)}): ", BRAND_INK, bold=True), input_func)

        if choice == "1":
            create_request_flow(manager, input_func)
        elif choice == "2":
            view_request_flow(manager, input_func)
        elif choice == "3":
            assign_analyst_flow(manager, input_func)
        elif choice == "4":
            update_status_flow(manager, input_func)
        elif choice == "5":
            search_flow(manager, input_func)
        elif choice == "6":
            summary_flow(manager)
        elif choice == "7":
            edit_analyst_flow(manager, input_func)
        elif choice == "8":
            manager.save()
            print(success_text("Requests saved.") + "\n")
        elif choice == exit_choice:
            manager.save()
            print(success_text("Data saved. Goodbye.") + "\n")
            break
        else:
            print(error_text(f"Invalid selection. Please enter a number from 1 to {len(options)}.") + "\n")


def main():
    manager = RequestManager()
    print(manager.load())
    try:
        main_menu(manager)
    except (KeyboardInterrupt, EOFError):
        print("\nInterrupted. Saving data...")
        manager.save()
    except OSError as error:
        print(f"Error: {error}")


if __name__ == "__main__":
    main()
