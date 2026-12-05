from ui import TaskUtils as task_utils
from zoneinfo import ZoneInfo
from TodoTypes import PayloadError, TodoUpdatePayload, CategoryCreateEditPayload, TodoCreatePayload
from typing import Union, Dict, Optional
import re

slots = {"1": "Early Morning",
         "2": "Before Breakfast",
         "3": "Before Lunch",
         "4": "Evening",
         "5": "Before Dinner",
         "6": "Before Sleep",
         "None": "Anytime",}


# Validations
def __validateTimeSlot(timeSlot: Optional[str]) -> bool:
    if timeSlot and (timeSlot.isdigit()):
        timeSlotInt = int(timeSlot)
        if not (timeSlotInt >= 1 and timeSlotInt <= 6):
            return False
    return True


def __validateRemindBeforeDays(remind: Optional[str]) -> bool:
    if remind and (not remind.isdigit()):
        return False
    return True


def validateDueDate(dueDate: Optional[str]) -> bool:
    try:
        if dueDate:
            task_utils.get_local_datetime_object(dueDate).timestamp()
    except ValueError:
        return False
    return True


def validateDuration(duration: Optional[str]) -> bool:
    if duration and (not duration.isdigit()):
        return False
    return True


def validateCreateEditPayload(formData: Dict[str, str], todo_id: Optional[int]=None) -> Union[PayloadError, TodoUpdatePayload, TodoCreatePayload]:
    errors: PayloadError = {"globalErrors": [], "tag": "payloadError"}

    if(__validateTimeSlot(formData.get("slot")) is False):
        errors["globalErrors"].append("Invalid Time Slot")

    if(__validateRemindBeforeDays(formData.get('remindBeforeDays')) is False):
        errors["globalErrors"].append("Remind before days should be a number")

    if(validateDueDate(formData.get('dueDate')) is False):
        errors["globalErrors"].append("Invalid Due Date. Format should be yyyy-MM-DD")

    if(validateDuration(formData.get('duration')) is False):
        errors["globalErrors"].append("Invalid Duration. Should be a number")

    if len(errors["globalErrors"]) > 0:
        return errors

    if todo_id:
        data: Union[TodoUpdatePayload, TodoCreatePayload] = {"due_date": None,
                                                             "frequency": formData.get('frequency'),
                                                             "task": formData.get('taskTitle'),
                                                             "timeSlot": None,
                                                             "remindBeforeDays": None,
                                                             "trackHabit": formData.get("trackHabit") == "on",
                                                             "category": formData.get("category"),
                                                             "todo_id": todo_id,
                                                             "description": formData.get('description'),
                                                             "duration": None,
                                                             "tag": "todoUpdatePayload"
                                                             }
    else:
        data = {"due_date": None,
                "frequency": formData.get('frequency'),
                "task": formData.get('taskTitle'),
                "timeSlot": None,
                "remindBeforeDays": None,
                "trackHabit": formData.get("trackHabit") == "on",
                "category": formData.get("category"),
                "todo_id": todo_id,
                "description": formData.get('description'),
                "duration": None,
                "tag": "todoCreatePayload"
                }

    if 'slot' in formData and formData['slot'] == "None":
        data['timeSlot'] = None
    elif 'slot' in formData:
        data['timeSlot'] = int(formData['slot'])

    if 'dueDate' in formData and formData['dueDate'] != "":
        data['due_date'] = task_utils.get_local_datetime_object(formData["dueDate"]).astimezone(ZoneInfo("UTC")).replace(tzinfo=None)

    remindBeforeDays = formData.get("remindBeforeDays")
    if remindBeforeDays and remindBeforeDays.isdigit():
        data["remindBeforeDays"] = int(remindBeforeDays)

    duration = formData.get("duration")
    if duration and duration.isdigit():
        data["duration"] = int(duration)

    return data

def validateCreateEditCategoryPayload(formData: Dict[str, str]) -> Union[PayloadError, CategoryCreateEditPayload]:
    errors: PayloadError = {"globalErrors": [], "tag": "payloadError"}
    displayName = formData.get("displayName")
    internalName = formData.get("internalName")
    backgroundColor = formData.get("backgroundColor")

    if(displayName is None or re.fullmatch("[A-Z][a-z0-9]{2,10}", displayName) is None):
        errors["globalErrors"].append("Invalid Display Name")

    if(internalName is None or re.fullmatch("[a-z0-9]{3,11}", internalName) is None):
        errors["globalErrors"].append("Invalid Internal Name")

    if(backgroundColor is None or re.fullmatch("#[a-f0-9]{6}", backgroundColor) is None):
        errors["globalErrors"].append("Invalid Background Color")

    if len(errors["globalErrors"]) > 0:
        return errors
    elif internalName and displayName and backgroundColor:
        data: CategoryCreateEditPayload = {
            "internal_name": internalName,
            "display_name": displayName,
            "background_color": backgroundColor,
            "tag": "categoryCreateEditPayload"
        }
        return data
    else:
        errors["globalErrors"].append("Error while validation Category Create/Edit Payload")
        return errors
