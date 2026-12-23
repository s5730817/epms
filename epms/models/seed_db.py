
import logging

from epms.models import Category, Part, User, UserStock
import random
from werkzeug.security import generate_password_hash

logger = logging.getLogger(__name__)

"""
Database seed file for testing.

Creates:
- Categories
- Real electronic components assigned to categories
- Users
- User stock entries with random quantities
"""


def seed_db(db):

    # --------------------------------------------------
    # Categories and real electronic components
    # --------------------------------------------------

    print("-----------THIS WILL REMOVE AND COMPLETELY REBUILD THE DATABASE-----------")
    print("------------------- Do you still want to proceed? [YES/n] ------------------")
    print("INPUT >>> ", end="")
    answer = input().lower()
    while answer != "YES" and answer != "n":
        answer = input("Please enter `YES` or `n` >>> ").lower()

    if answer == "n":
        print("DB seeding cancelled")
        logger.info("DB seeding cancelled")
        return None
    
    components = {
        "Connectors": [
            ("Molex Micro-Fit 3.0 43025-0200",
             "https://www.molex.com/"),
            ("JST XH B2B-XH-A",
             "https://www.jst.com/"),
            ("JST PH B2B-PH-K",
             "https://www.jst.com/"),
            ("Molex KK 254 22-01-3027",
             "https://www.molex.com/"),
            ("TE Connectivity 1-480424-0",
             "https://www.te.com/"),
            ("Amphenol FCI 10118194-0001LF",
             "https://www.amphenol-cs.com/"),
            ("WAGO 221-412",
             "https://www.wago.com/"),
            ("Phoenix Contact 1757019",
             "https://www.phoenixcontact.com/"),
            ("Molex Mini-Fit Jr 39-01-2020",
             "https://www.molex.com/"),
            ("JST XH B3B-XH-A",
             "https://www.jst.com/"),
        ],

        "Sensors": [
            ("Bosch BME280 Environmental Sensor",
             "https://www.bosch-sensortec.com/"),
            ("Bosch BMP280 Pressure Sensor",
             "https://www.bosch-sensortec.com/"),
            ("Texas Instruments LM35 Temperature Sensor",
             "https://www.ti.com/"),
            ("DHT22 Temperature and Humidity Sensor",
             "https://www.adafruit.com/"),
            ("Vishay TCRT5000 Reflective Sensor",
             "https://www.vishay.com/"),
            ("HC-SR04 Ultrasonic Distance Sensor",
             "https://www.sparkfun.com/"),
            ("MPU-6050 Accelerometer and Gyroscope",
             "https://invensense.tdk.com/"),
            ("Honeywell SS49E Hall Effect Sensor",
             "https://www.honeywell.com/"),
            ("Texas Instruments TMP36 Temperature Sensor",
             "https://www.ti.com/"),
            ("Sharp GP2Y0A21YK0F Distance Sensor",
             "https://global.sharp/"),
        ],

        "Power": [
            ("Texas Instruments LM7805 Voltage Regulator",
             "https://www.ti.com/"),
            ("Texas Instruments LM7812 Voltage Regulator",
             "https://www.ti.com/"),
            ("Texas Instruments LM317 Adjustable Regulator",
             "https://www.ti.com/"),
            ("Texas Instruments LM2596 Buck Converter",
             "https://www.ti.com/"),
            ("Texas Instruments TPS5430 Buck Converter",
             "https://www.ti.com/"),
            ("Mean Well IRM-05-5 AC/DC Power Supply",
             "https://www.meanwell.com/"),
            ("Texas Instruments L7809CV Voltage Regulator",
             "https://www.st.com/"),
            ("Microchip MCP1700-3302E Voltage Regulator",
             "https://www.microchip.com/"),
            ("Texas Instruments TLV1117-33 Voltage Regulator",
             "https://www.ti.com/"),
            ("Texas Instruments TPS7A4901 Voltage Regulator",
             "https://www.ti.com/"),
        ],

        "Protection": [
            ("Littelfuse 5x20mm 1A Fuse",
             "https://www.littelfuse.com/"),
            ("Littelfuse 5x20mm 2A Fuse",
             "https://www.littelfuse.com/"),
            ("Bourns MF-R050 Resettable Fuse",
             "https://www.bourns.com/"),
            ("Bourns MF-R110 Resettable Fuse",
             "https://www.bourns.com/"),
            ("STMicroelectronics SMAJ5.0A TVS Diode",
             "https://www.st.com/"),
            ("STMicroelectronics SMAJ12A TVS Diode",
             "https://www.st.com/"),
            ("Littelfuse SMBJ24A TVS Diode",
             "https://www.littelfuse.com/"),
            ("STMicroelectronics TYN612 SCR",
             "https://www.st.com/"),
            ("Vishay 1.5KE6.8A TVS Diode",
             "https://www.vishay.com/"),
            ("Littelfuse 10A Blade Fuse",
             "https://www.littelfuse.com/"),
        ],

        "ICs": [
            ("Texas Instruments NE555P Timer IC",
             "https://www.ti.com/"),
            ("Microchip ATmega328P Microcontroller",
             "https://www.microchip.com/"),
            ("Texas Instruments LM358 Operational Amplifier",
             "https://www.ti.com/"),
            ("Texas Instruments LM324 Operational Amplifier",
             "https://www.ti.com/"),
            ("STMicroelectronics STM32F103C8T6",
             "https://www.st.com/"),
            ("Microchip PIC16F877A Microcontroller",
             "https://www.microchip.com/"),
            ("Texas Instruments CD4017BE Decade Counter",
             "https://www.ti.com/"),
            ("Texas Instruments SN74HC595N Shift Register",
             "https://www.ti.com/"),
            ("Texas Instruments ULN2003AN Driver IC",
             "https://www.ti.com/"),
            ("Texas Instruments LM393 Comparator",
             "https://www.ti.com/"),
        ],

        "Diodes": [
            ("1N4001 Rectifier Diode",
             "https://www.vishay.com/"),
            ("1N4007 Rectifier Diode",
             "https://www.vishay.com/"),
            ("1N4148 Switching Diode",
             "https://www.vishay.com/"),
            ("1N5819 Schottky Diode",
             "https://www.onsemi.com/"),
            ("1N5408 Rectifier Diode",
             "https://www.vishay.com/"),
            ("BAT54 Schottky Diode",
             "https://www.nexperia.com/"),
            ("1N4733A 5.1V Zener Diode",
             "https://www.onsemi.com/"),
            ("1N4742A 12V Zener Diode",
             "https://www.onsemi.com/"),
            ("UF4007 Fast Recovery Diode",
             "https://www.vishay.com/"),
            ("SS14 Schottky Diode",
             "https://www.diodes.com/"),
        ],

        "Resistors": [
            ("Yageo CFR-25JB-52-100R 100 Ohm Resistor",
             "https://www.yageo.com/"),
            ("Yageo CFR-25JB-52-220R 220 Ohm Resistor",
             "https://www.yageo.com/"),
            ("Yageo CFR-25JB-52-330R 330 Ohm Resistor",
             "https://www.yageo.com/"),
            ("Yageo CFR-25JB-52-1K 1k Ohm Resistor",
             "https://www.yageo.com/"),
            ("Yageo CFR-25JB-52-4K7 4.7k Ohm Resistor",
             "https://www.yageo.com/"),
            ("Yageo CFR-25JB-52-10K 10k Ohm Resistor",
             "https://www.yageo.com/"),
            ("Yageo CFR-25JB-52-47K 47k Ohm Resistor",
             "https://www.yageo.com/"),
            ("Yageo CFR-25JB-52-100K 100k Ohm Resistor",
             "https://www.yageo.com/"),
            ("Yageo CFR-25JB-52-1M 1M Ohm Resistor",
             "https://www.yageo.com/"),
            ("Yageo CFR-25JB-52-10R 10 Ohm Resistor",
             "https://www.yageo.com/"),
        ],
    }

    # --------------------------------------------------
    # Existing users (unchanged)
    # --------------------------------------------------

    usernames = ["Alice", "Bob", "Simon", "Henry", "Andrew", "Steve"]

    # --------------------------------------------------
    # Reset database
    # --------------------------------------------------

    # WARNING: This deletes all existing database data.
    db.drop_all()
    db.create_all()

    # --------------------------------------------------
    # Seed categories and parts
    # --------------------------------------------------

    category_objects = []
    part_objects = []

    for category_name, parts in components.items():

        category = Category(name=category_name)

        db.session.add(category)
        db.session.flush()

        category_objects.append(category)

        for part_name, doc_link in parts:

            part = Part(
                name=part_name,
                cat_id=category.id,
                doc_link=doc_link
            )

            db.session.add(part)
            part_objects.append(part)

    # --------------------------------------------------
    # Seed users
    # --------------------------------------------------

    user_objects = []

    for name in usernames:    
        user = User(
            username=name.lower(),
            email=f"{name.lower()}@test.com",
            password_hash=generate_password_hash(
                password=f"Epms-{name.title()}2026!"
            )
        )
        user.is_admin = user.username == "alice"
        db.session.add(user)
        user_objects.append(user)

    # Ensure users and parts have IDs
    db.session.flush()

    # --------------------------------------------------
    # Seed user stock
    # --------------------------------------------------

    for user in user_objects:

        # Each user owns a random selection of parts
        owned_parts = random.sample(
            part_objects,
            k=random.randint(10, min(40, len(part_objects)))
        )

        for part in owned_parts:

            stock = UserStock(
                user_id=user.id,
                part_id=part.id,
                quantity=random.randint(1, 100)
            )

            db.session.add(stock)

    # --------------------------------------------------
    # Commit database
    # --------------------------------------------------

    db.session.commit()

    logger.info("Created %d categories", len(category_objects))
    logger.info("Created %d parts", len(part_objects))
    logger.info("Created %d users", len(user_objects))
    logger.info("Created %d stock entries", UserStock.query.count())
