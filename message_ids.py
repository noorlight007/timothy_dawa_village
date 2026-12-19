from mongoengine import *
from datetime import datetime

# Connection url with Mongodb database
connect(host = "mongodb://127.0.0.1:27017/timothy?directConnection=true&serverSelectionTimeoutMS=2000&appName=mongosh+2.7.0")

class DawaMessageIds(Document):
    msg_id = StringField(required = True)



def add_message_id(msg_id):

    check_msg_id_exist = DawaMessageIds.objects(msg_id = str(msg_id)).first()
    
    if check_msg_id_exist:
        return False
    
    else:
        DawaMessageIds(
            msg_id = str(msg_id)
        ).save()

        return True