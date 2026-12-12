# Home Assistant Add-on: AutMAutist REST server

AutoMAutist REST — Representational State Transfer for your smart home and cognitive rest for your mind. An autonomous, local-first digital assistant, coach and caretaker that handles routines, sensory regulation and caregiver handshakes, so you don't have to carry everything in your head as weight on your shoulders.

## Installation

Follow these steps to get the add-on installed on your system:

1. Navigate in your Home Assistant frontend to **Supervisor** -> **Add-on Store**.
2. Find the "AutoMAutist REST Server" add-on and click it.
3. Click on the "INSTALL" button.

## WARNING

This add-on will only work with AutoMAutist, by Gunther Voet.

## Tasks, Escalation & Action Providers (`/ui/tasks/`)

AutoMAutist includes a standalone, neurodivergent-friendly **Communication Cards, Tasks, Snooze & Multi-Stage Escalation Engine** alongside a multi-protocol **Action Provider Bridge**.

### 1. Deployment Modes (Home Assistant ADD-ON vs. Standalone)..
* **Home Assistant Add-on Mode:** Automatically detects `SUPERVISOR_TOKEN`, stores data in `/share/automautist_db/db.sqlite3` and pre-configures the `hass-main` provider (`http://supervisor/core`).
* **Standalone / Other Domotica Mode:** Runs cleanly on any Docker host or Linux server (`RUNTIME_MODE=STANDALONE`, `/app/storage/db.sqlite3` on port `19761`) and integrates directly with **Zigbee2MQTT / Mosquitto (`mqtt_publish`)**, **OpenHAB / Habitat / Webhooks (`http_json_push`)** and **Pushover (`http_form_push`)**.

### 2. Tasks API Endpoints and their use..

| Action | Method & Path | Description |
| :--- | :--- | :--- |
| **Start Task** | `POST /api/tasks/<slug>/start/` | Starts a tracked task, create a CRC8 snooze token and launches `alarm` actions. |
| **Monitor Task** | `GET /api/tasks/monitor/<run_uuid>/` | Returns live state, `human_duration` (`24m`, `1h 15m`) and theme colors. |
| **Snooze** | `POST /api/tasks/snooze/<run_uuid>/` | Delays next nag; escalates to `maximum` stage when max snoozing is reached. |
| **SuperSnooze** | `POST /api/tasks/supersnooze/<run_uuid>/` | Extended pause (`SNOOZE_SUPER`) using `supersnooze.minutes` (default `120m`). |
| **Direct Ack / Clear** | `POST /api/tasks/ack/<run_uuid>/` | Silences (`ALERT_CLEAR_ACK`), retires (`ALERT_RETIRE_ACK`) or closes the task. |
| **2FA / 3FA Ack** | `POST /api/tasks/2fack/<run_uuid>/` | Verifies `challenge_code` (and `third_factor_code` for 3FA) before closing task. |
| **Caregiver 2FA Portal** | `GET/POST /tasks/confirm/<run_uuid>/` | Mobile-friendly confirmation page for links sent via text messaging. |

### 3. Jinja2 Template Variables in Action Payloads..
Every action template (`alarm`, `snooze`, `supersnooze`, `maximum`, `secondary`, `clear`) supports sandboxed Jinja2 variables:
* `{{ slug }}`, `{{ friendly_name }}`, `{{ description }}`
* `{{ run_uuid }}`, `{{ token }}`, `{{ stage }}`
* `{{ snooze_count }}`, `{{ super_snooze_count }}`, `{{ nag_count }}`
* `{{ open_minutes }}`, `{{ human_duration }}` (e.g. `1h 15m`)
* `{{ mood_label }}`, `{{ mood_color }}`, `{{ emotional_mood }}` (cognitive/mood state)
* `{{ params.<key> }}` (any custom parameter defined in the task's parameter builder)

### 4. Example Trigger Action Configurations..

#### Home Assistant Light Flash + TTS (`hass_service`)
```json
{
  "alarm": [
    {
      "provider": "hass-main",
      "template": {
        "domain": "tts",
        "service": "speak",
        "service_data": {
          "entity_id": "tts.piper",
          "media_player_entity_id": "{{ params['target.media_player'] | default('media_player.google_nest') }}",
          "message": "Reminder: {{ friendly_name }}."
        }
      }
    }
  ]
}
```

#### Pushover Alert with 2FA/3FA Confirmation Requirement (`http_form_push`)
```json
{
  "maximum": [
    {
      "provider": "pushover-primary",
      "template": {
        "title": "Escalation - {{ friendly_name }}",
        "message": "Task open for {{ human_duration }} ({{ nag_count }}X). Acknowledge here: {{ params.public_confirm_url | default('http://homeassistant.local:19761') }}/tasks/confirm/{{ run_uuid }}/",
        "priority": 1
      }
    }
  ]
}
```

#### Direct Zigbee2MQTT / Standalone Broker (`mqtt_publish`)
```json
{
  "alarm": [
    {
      "provider": "mosquitto-local",
      "template": {
        "topic": "zigbee2mqtt/Desk Lamp/set",
        "payload": {"state": "ON", "effect": "blink"},
        "qos": 1
      }
    }
  ]
}
```

### 5. Scoped M2M Tokens & Audit Logs
* **M2M Tokens:** Open `/ui/tasks/` → **M2M Tokens** to create stateless `ama_...` Bearer tokens, scoped to a single task/provider UUID with optional expiration days, CIDR IP ranges and BGP ASN restrictions.
* **System & Failure Logs:** Open `/ui/tasks/` → **System & Failure Logs** to inspect recent `/api/*` HTTP errors (`401`/`403`/`423`) and outbound provider delivery responses.


## Autism & Neurodivergent Digital Communication Cards (`/assist/card/`)

AutoMAutist includes an instant, high-contrast **Digital Communication & Emergency Assist Card** system which is especially designed for autistic and neurodivergent individuals during non-speaking episodes, sensory overload, shutdowns or meltdowns. 
It exposes the real-time cognetive support profile stand-alone and also to the **Home Assistant Custom Integration**.

### 6. Key Capabilities
* **Instant High-Visibility Assist Card (`/assist/card/`):** Displays clear, zero-friction visual communication badges, active sensory/cognitive state (`Fine`, `Overstimulated`, `Shutdown`, `Meltdown`, `Non-Speaking`), calming instructions and emergency caregiver contact details on any phone, wall tablet or kiosk.
* **Two-Way Caregiver & Emergency Handshake:** Allows bystanders, paramedics or caregivers to view immediate support needs ("Please lower lights and speak calmly", "Do not touch") and trigger a verified caregiver check-in or alert escalation without navigating complex menus.
* **Custom Neurodivergent Profiles:** Supports customizable communication presets (e.g., *Non-Speaking Mode*, *Sensory Overload*, *Medical / Allergy Info*, *Preferred Calming Routine*) so each household member can tailor what is shown on screen.
* **Extensible & Custom-Made Support:** Extensible & Custom-Made Support: Includes full support for extending profiles via stateless tokens but also through JSON (automautist-assist-cards.json) with custom-made communication directives and visual communication badges.

### 7. Home Assistant Integration Data Sharing
When paired with the **AutoMAutist Home Assistant Custom Integration** (via the REST endpoints), your active communication card and cognitive state are automatically shared as Home Assistant sensors and attributes:
* **Live Cognitive & Communication State:** Exposes the active mental/sensory state (`sensor.automautist_mental_state`), active communication card mode and custom support notes directly into Home Assistant or stand-alone with its built in server.
* **Automated Sensory Environment Adaptation:** Home Assistant automations and adaptive dashboards can react immediately when a meltdown, shutdown or non-speaking card is activated—such as dimming lights, muting loud TTS announcements (`input_boolean.glados_muffling_matrix`), pausing non-urgent task nags or notifying a trusted caregiver.
* **Unified Context in Task Alerts:** Action templates (`alarm`, `maximum`, `secondary`) automatically receive `{{ mood_label }}`, `{{ mood_color }}` and `{{ emotional_mood }}` so caregiver alerts include live context about the user's current communication capacity.


### 8. Works together with (custom) hardware, embedded devices and other assistive devices

This software has been tested daily by the programmer of this assistive suite for over 15 years (with 8 prototypes) and is now finally ready to be released to the public. The Shower Timer, Toilet Buddy, Kitchen Prince, Bedroom Guard, Document Manager and other hardware will be released after the REST server has reached its final porting milestone.

Everything in this suite is built directly upon working prototypes tested in real-world daily living. More tools will continue to be added, alongside a dedicated mobile app for offline assistance (such as the autism communication cards)

I have made it my passion and hobby for over 20 years to create algorithms, routines, hardware and software to make daily life easier—especially when neurodivergent.

This software is also helpful for Alzheimer's, Parkinson's, ADHD, OCD and related conditions. Why worry on a daily basis when the dread can be automated?

Enjoy and hopefully this software will assist you in every possible way toward supervised or independent living with the highest quality of life.


# Gunther Voet
