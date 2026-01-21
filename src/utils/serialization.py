import json
import datetime

class FirestoreEncoder(json.JSONEncoder):
    """
    JSON Encoder that handles Firestore timestamps and other datetime objects.
    """
    def default(self, obj):
        if isinstance(obj, (datetime.date, datetime.datetime)):
            return obj.isoformat()
        # Attempt to handle other types that might look like timestamps
        if hasattr(obj, 'isoformat') and callable(obj.isoformat):
            return obj.isoformat()
            
        return super().default(obj)

def json_dumps_with_dates(data, **kwargs):
    """
    Helper function to dump JSON with date support.
    """
    return json.dumps(data, cls=FirestoreEncoder, **kwargs)
