

business = {"phone": "072096969"}

def validate():
    choice = input("Input phone: ")
    if choice == business["phone"]:
        return f"The business choice is {business}"
    return "Phone number not found."

print(validate())
