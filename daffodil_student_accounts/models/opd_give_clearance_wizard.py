# -*- coding: utf-8 -*-
from datetime import datetime
from dateutil import parser
from odoo import api, fields, models, tools, _
from odoo.exceptions import ValidationError, UserError
import calendar
import math
import re
import requests
import json




