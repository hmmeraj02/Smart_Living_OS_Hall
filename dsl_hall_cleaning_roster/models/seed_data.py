# -*- coding: utf-8 -*-
"""Multi-hall seeding and RASG-2 default data (aligned with GitHub RASG-2 Roster)."""

from .roster_constants import to_bn_num

DEFAULT_NOTICES = {
    'doorCardInstructionBn': (
        'আবাসিক ছাত্রীদের প্রতি নির্দেশনা: পরিষ্কার করার নির্ধারিত সময়ে কক্ষে কোনো ছাত্রী উপস্থিত না থাকলে '
        'পরিচ্ছন্নতাকর্মী কক্ষ পরিষ্কার করবেন না। তবে, ছাত্রীরা হল কর্তৃপক্ষের মাধ্যমে কাউকে উপস্থিত রাখার '
        'ব্যবস্থা করলে পরিষ্কার করা হবে। কক্ষে কেউ না থাকার কারণে পরিষ্কার করা সম্ভব না হলে পরবর্তীতে তা '
        'আর পরিষ্কার করা হবে না; শুধুমাত্র পরিচ্ছন্নতাকর্মী অন্য কাজে নিযুক্ত থাকলে বা তাঁর কারণে পরিষ্কার করা '
        'সম্ভব না হলে পরবর্তী তারিখে তা পরিষ্কার করা হবে। কাজ শেষে সুপারভাইজার তা যাচাই করে স্বাক্ষর করবেন।'
    ),
    'emergencyBackupRuleBn': (
        'আকস্মিক ছুটি বা অনুপস্থিতির বিকল্প ব্যবস্থা: কোনো তলার নির্ধারিত কর্মী হঠাৎ অসুস্থ বা অনুপস্থিত '
        'থাকলে সহায়ক দলের কর্মী (আলেমা খাতুন / মোসাঃ সুফিয়া বেগম / মোসাঃ ঝর্ণা আক্তার) তাৎক্ষণিকভাবে ওই তলার '
        'প্রাত্যহিক পরিচ্ছন্নতা ও কক্ষ পরিষ্কারের দায়িত্ব পালন করবেন। কোনো অবস্থাতেই কোনো তলার কাজ অসমাপ্ত থাকবে না।'
    ),
    'hallNameBn': 'ছাত্রী হল (RASG-2) • মেইনটেন্যান্স সেকশন (DIU)',
    'institutionNameBn': 'ড্যাফোডিল ইন্টারন্যাশনাল ইউনিভার্সিটি',
    'maintenanceRuleBn': (
        'রক্ষণাবেক্ষণ ও উন্নয়ন কাজের নিয়মাবলি: হলে কোনো মেরামত বা উন্নয়ন কাজের জন্য বহিরাগত কর্মী প্রবেশ '
        'করলে নিরাপত্তাকর্মী তাঁদের নির্ধারিত স্থানে নিয়ে যাবেন। এরপর সংশ্লিষ্ট তলার পরিচ্ছন্নতাকর্মী কাজ শেষ '
        'হওয়া পর্যন্ত উপস্থিত থেকে তদারকি করবেন এবং কাজ শেষে স্থানটি পরিষ্কার করবেন।'
    ),
    'officeHoursBn': 'সকাল ৭:৩০ মি. হতে বিকাল ৪:৩০ মি. পর্যন্ত',
    'rosterEndDate': '2027-01-12',
    'rosterPeriodBn': '১৪ ডিসেম্বর ২০২৬ হতে ১২ জানুয়ারি ২০২৭ পর্যন্ত',
    'rosterStartDate': '2026-12-14',
    'rosterTitleBn': 'পরিচ্ছন্নতা কার্যক্রম ও মাসিক দায়িত্ব বণ্টন সূচি',
    'workerMonthlyHeaderBn': (
        'নির্ধারিত তলার সকল পরিচ্ছন্নতার কাজ। যেমন: ময়লার ঝুড়ি ও বালতি পরিষ্কার, করিডোর ঝাড়ু দেওয়া ও মোছা, '
        '২টি ওয়াশরুম জোন ক্লিনিং, ৩টি রুম বারান্দাসহ ঝাড়ু দেওয়া ও মোছা, ১টি রুমের সকল ফ্যান ও জানালা পরিষ্কার, '
        'বারান্দাসহ ফ্লোর ঝাড়ু দেওয়া ও মোছা।'
    ),
}

DEFAULT_STAFF = [
    {'sl': 1, 'name': 'Mst. Monsura', 'nameBn': 'মোছাঃ মনছোরা', 'employeeId': '760000438', 'floorKey': '2', 'weeklyOff': 'Friday', 'assignedRole': 'Floor 2', 'assignedRoleBn': '২য় তলা (কক্ষ ২০১–২২৯)', 'dutyCategory': 'Residential Floor Cleaner', 'dutyCategoryBn': 'ফ্লোর পরিচ্ছন্নতাকর্মী', 'auxiliaryResponsibilityBn': '২য় তলার পানির ফিল্টারের বাহ্যিক অংশ পরিষ্কার'},
    {'sl': 2, 'name': 'Ms. Taslima Khatun', 'nameBn': 'মোসাঃ তাসলিমা খাতুন', 'employeeId': '760000265', 'floorKey': '3', 'weeklyOff': 'Friday', 'assignedRole': 'Floor 3', 'assignedRoleBn': '৩য় তলা (কক্ষ ৩০১–৩২৯)', 'dutyCategory': 'Residential Floor Cleaner', 'dutyCategoryBn': 'ফ্লোর পরিচ্ছন্নতাকর্মী', 'auxiliaryResponsibilityBn': '৩য় তলার পানির ফিল্টারের বাহ্যিক অংশ পরিষ্কার'},
    {'sl': 3, 'name': 'Soriya Begum', 'nameBn': 'সরিয়া বেগম', 'employeeId': '760000168', 'floorKey': '4', 'weeklyOff': 'Friday', 'assignedRole': 'Floor 4', 'assignedRoleBn': '৪র্থ তলা (কক্ষ ৪০১–৪২৯)', 'dutyCategory': 'Residential Floor Cleaner', 'dutyCategoryBn': 'ফ্লোর পরিচ্ছন্নতাকর্মী', 'auxiliaryResponsibilityBn': '৪র্থ তলার পানির ফিল্টারের বাহ্যিক অংশ পরিষ্কার'},
    {'sl': 4, 'name': 'Shrifa Akter', 'nameBn': 'শরিফা আক্তার', 'employeeId': '760000364', 'floorKey': '5', 'weeklyOff': 'Friday', 'assignedRole': 'Floor 5', 'assignedRoleBn': '৫ম তলা (কক্ষ ৫০১–৫২৯)', 'dutyCategory': 'Residential Floor Cleaner', 'dutyCategoryBn': 'ফ্লোর পরিচ্ছন্নতাকর্মী', 'auxiliaryResponsibilityBn': '৫ম তলার পানির ফিল্টারের বাহ্যিক অংশ পরিষ্কার'},
    {'sl': 5, 'name': 'Ms. Nasima Begum', 'nameBn': 'মোসাঃ নাসিমা বেগম', 'employeeId': '760000264', 'floorKey': '6', 'weeklyOff': 'Friday', 'assignedRole': 'Floor 6', 'assignedRoleBn': '৬ষ্ঠ তলা (কক্ষ ৬০১–৬২৯)', 'dutyCategory': 'Residential Floor Cleaner', 'dutyCategoryBn': 'ফ্লোর পরিচ্ছন্নতাকর্মী', 'auxiliaryResponsibilityBn': '৬ষ্ঠ তলার পানির ফিল্টারের বাহ্যিক অংশ পরিষ্কার'},
    {'sl': 6, 'name': 'Mst. Mim', 'nameBn': 'মোসাঃ মিম', 'employeeId': '760000199', 'floorKey': '7', 'weeklyOff': 'Friday', 'assignedRole': 'Floor 7', 'assignedRoleBn': '৭ম তলা (কক্ষ ৭০১–৭২৯)', 'dutyCategory': 'Residential Floor Cleaner', 'dutyCategoryBn': 'ফ্লোর পরিচ্ছন্নতাকর্মী', 'auxiliaryResponsibilityBn': '৭ম তলার পানির ফিল্টারের বাহ্যিক অংশ পরিষ্কার'},
    {'sl': 7, 'name': 'Rulia Khatun', 'nameBn': 'রুলিয়া খাতুন', 'employeeId': '760000177', 'floorKey': '8', 'weeklyOff': 'Thursday', 'assignedRole': 'Floor 8', 'assignedRoleBn': '৮ম তলা (কক্ষ ৮০১–৮২৯)', 'dutyCategory': 'Residential Floor Cleaner', 'dutyCategoryBn': 'ফ্লোর পরিচ্ছন্নতাকর্মী', 'auxiliaryResponsibilityBn': '৮ম তলার পানির ফিল্টারের বাহ্যিক অংশ পরিষ্কার'},
    {'sl': 8, 'name': 'Eyasmin Begum', 'nameBn': 'ইয়াসমিন বেগম', 'employeeId': '760000084', 'floorKey': '9', 'weeklyOff': 'Thursday', 'assignedRole': 'Floor 9', 'assignedRoleBn': '৯ম তলা (কক্ষ ৯০১–৯২৯)', 'dutyCategory': 'Residential Floor Cleaner', 'dutyCategoryBn': 'ফ্লোর পরিচ্ছন্নতাকর্মী', 'auxiliaryResponsibilityBn': '৯ম তলার পানির ফিল্টারের বাহ্যিক অংশ পরিষ্কার'},
    {'sl': 9, 'name': 'Mst. Fatema Khatun', 'nameBn': 'মোসাঃ ফাতেমা খাতুন', 'employeeId': '760000361', 'floorKey': '10', 'weeklyOff': 'Thursday', 'assignedRole': 'Floor 10', 'assignedRoleBn': '১০ম তলা (কক্ষ ১০০১–১০২৯)', 'dutyCategory': 'Residential Floor Cleaner', 'dutyCategoryBn': 'ফ্লোর পরিচ্ছন্নতাকর্মী', 'auxiliaryResponsibilityBn': '১০ম তলার পানির ফিল্টারের বাহ্যিক অংশ পরিষ্কার'},
    {'sl': 10, 'name': 'Ms. Mst. Hana Akther', 'nameBn': 'মোসাঃ হানা আক্তার', 'employeeId': '760000219', 'floorKey': '11', 'weeklyOff': 'Wednesday', 'assignedRole': 'Floor 11', 'assignedRoleBn': '১১তম তলা (কক্ষ ১১০১–১১২৯)', 'dutyCategory': 'Residential Floor Cleaner', 'dutyCategoryBn': 'ফ্লোর পরিচ্ছন্নতাকর্মী', 'auxiliaryResponsibilityBn': '১১তম তলার পানির ফিল্টারের বাহ্যিক অংশ পরিষ্কার'},
    {'sl': 11, 'name': 'Fatema Akter', 'nameBn': 'ফাতেমা আক্তার', 'employeeId': '760000187', 'floorKey': '12', 'weeklyOff': 'Wednesday', 'assignedRole': 'Floor 12', 'assignedRoleBn': '১২তম তলা (কক্ষ ১২০১–১২২৯)', 'dutyCategory': 'Residential Floor Cleaner', 'dutyCategoryBn': 'ফ্লোর পরিচ্ছন্নতাকর্মী', 'auxiliaryResponsibilityBn': '১২তম তলার পানির ফিল্টারের বাহ্যিক অংশ পরিষ্কার'},
    {'sl': 12, 'name': 'Ms. Mst. Mabia Khatun', 'nameBn': 'মোসাঃ মাবিয়া খাতুন', 'employeeId': '760000241', 'floorKey': '13', 'weeklyOff': 'Wednesday', 'assignedRole': 'Floor 13', 'assignedRoleBn': '১৩তম তলা (কক্ষ ১৩০১–১৩২৯)', 'dutyCategory': 'Residential Floor Cleaner', 'dutyCategoryBn': 'ফ্লোর পরিচ্ছন্নতাকর্মী', 'auxiliaryResponsibilityBn': '১৩তম তলার পানির ফিল্টারের বাহ্যিক অংশ পরিষ্কার'},
    {'sl': 13, 'name': 'Ms. Mst. Aduri Khatun', 'nameBn': 'মোসাঃ আদুরী খাতুন', 'employeeId': '760000266', 'floorKey': '14', 'weeklyOff': 'Tuesday', 'assignedRole': 'Floor 14', 'assignedRoleBn': '১৪তম তলা (কক্ষ ১৪০১–১৪২৯)', 'dutyCategory': 'Residential Floor Cleaner', 'dutyCategoryBn': 'ফ্লোর পরিচ্ছন্নতাকর্মী', 'auxiliaryResponsibilityBn': '১৪তম তলার পানির ফিল্টারের বাহ্যিক অংশ পরিষ্কার'},
    {'sl': 14, 'name': 'Mst. Munniara Khatun', 'nameBn': 'মোসাঃ মুন্নিয়ারা খাতুন', 'employeeId': '760000269', 'floorKey': '15', 'weeklyOff': 'Tuesday', 'assignedRole': 'Floor 15', 'assignedRoleBn': '১৫তম তলা (কক্ষ ১৫০১–১৫২৯)', 'dutyCategory': 'Residential Floor Cleaner', 'dutyCategoryBn': 'ফ্লোর পরিচ্ছন্নতাকর্মী', 'auxiliaryResponsibilityBn': '১৫তম তলার পানির ফিল্টারের বাহ্যিক অংশ পরিষ্কার'},
    {'sl': 15, 'name': 'Sabina Yasmin', 'nameBn': 'সাবিনা ইয়াসমিন', 'employeeId': '760000362', 'floorKey': '1', 'weeklyOff': 'Tuesday', 'assignedRole': 'Floor 1', 'assignedRoleBn': '১ম তলা (১৪টি কক্ষ ১০১–১১৪ ও ৪টি অফিস)', 'dutyCategory': 'Residential & Office Floor Cleaner', 'dutyCategoryBn': '১ম তলা ও অফিস পরিচ্ছন্নতাকর্মী', 'auxiliaryResponsibilityBn': '৪টি প্রশাসনিক অফিস কক্ষ প্রাত্যহিক পরিষ্কার, অভ্যর্থনা কক্ষ, প্রধান সিঁড়ি ল্যান্ডিং ও পানির ফিল্টার'},
    {'sl': 16, 'name': 'Asa Khatun Khokela', 'nameBn': 'আশা খাতুন খোকেলা', 'employeeId': '760000323', 'floorKey': 'G', 'weeklyOff': 'Monday', 'assignedRole': 'Ground Floor', 'assignedRoleBn': 'গ্রাউন্ড ফ্লোর (কমন স্পেস, স্টাডি, নামাজ ও টিভি রুম)', 'dutyCategory': 'Ground Floor & Common Area', 'dutyCategoryBn': 'গ্রাউন্ড ফ্লোর পরিচ্ছন্নতাকর্মী', 'auxiliaryResponsibilityBn': 'কমন স্পেস, স্টাডি রুম, নামাজের রুম, টিভি রুম ও মূল প্রবেশপথ লবি; রবিবার ও বুধবার সকাল ০৯:৩০–১১:১০ কমন ডাস্টবিন এলাকা (সামনের ও পেছনের কর্মীর সাথে)'},
    {'sl': 17, 'name': 'Mst. Mariom Khatun', 'nameBn': 'মোসাঃ মরিয়ম খাতুন', 'employeeId': '760000414', 'floorKey': 'EXT_FRONT', 'weeklyOff': 'Monday', 'assignedRole': 'Exterior Front Zone', 'assignedRoleBn': 'হলের বাইরের সামনের অংশ (Front Zone)', 'dutyCategory': 'Exterior & Landscape Specialist', 'dutyCategoryBn': 'বহির্ভাগ পরিচ্ছন্নতাকর্মী (সামনের অংশ)', 'auxiliaryResponsibilityBn': 'হলের সামনের প্রাঙ্গণ, বাগান ও চলাচলের পথ; রবিবার ও বুধবার সকাল ০৯:৩০–১১:১০ কমন ডাস্টবিন এলাকা (পেছনের ও গ্রাউন্ড ফ্লোরের কর্মীর সাথে)'},
    {'sl': 18, 'name': 'Sajuna Akter', 'nameBn': 'সাজুনা আক্তার', 'employeeId': '760000178', 'floorKey': 'EXT_BACK', 'weeklyOff': 'Monday', 'assignedRole': 'Exterior Back Zone', 'assignedRoleBn': 'হলের বাইরের পেছনের অংশ (Back Zone)', 'dutyCategory': 'Exterior & Drainage Specialist', 'dutyCategoryBn': 'বহির্ভাগ পরিচ্ছন্নতাকর্মী (পেছনের অংশ)', 'auxiliaryResponsibilityBn': 'হলের পেছনের প্রাঙ্গণ ও ড্রেন; রবিবার ও বুধবার সকাল ০৯:৩০–১১:১০ কমন ডাস্টবিন এলাকা (সামনের ও গ্রাউন্ড ফ্লোরের কর্মীর সাথে)'},
    {'sl': 19, 'name': 'Aymala Khatun', 'nameBn': 'আয়মালা খাতুন', 'employeeId': '760000171', 'floorKey': 'REL_1', 'weeklyOff': 'Sunday', 'assignedRole': 'Reliever 1', 'assignedRoleBn': 'রিলিভার-১', 'dutyCategory': 'Reliever Pool', 'dutyCategoryBn': 'রিলিভার কর্মী (বদলি দায়িত্ব)', 'auxiliaryResponsibilityBn': 'সপ্তাহে ৬ দিন ছুটিতে থাকা কর্মীদের পূর্ণাঙ্গ প্রাত্যহিক দায়িত্ব পালন'},
    {'sl': 20, 'name': 'Monjuara Begum', 'nameBn': 'মঞ্জুয়ারা বেগম', 'employeeId': '760000344', 'floorKey': 'REL_2', 'weeklyOff': 'Sunday', 'assignedRole': 'Reliever 2', 'assignedRoleBn': 'রিলিভার-২', 'dutyCategory': 'Reliever Pool', 'dutyCategoryBn': 'রিলিভার কর্মী (বদলি দায়িত্ব)', 'auxiliaryResponsibilityBn': 'সপ্তাহে ৬ দিন ছুটিতে থাকা কর্মীদের পূর্ণাঙ্গ প্রাত্যহিক দায়িত্ব পালন'},
    {'sl': 21, 'name': 'Moyna Khatun', 'nameBn': 'ময়না খাতুন', 'employeeId': '760000179', 'floorKey': 'REL_3', 'weeklyOff': 'Sunday', 'assignedRole': 'Reliever 3', 'assignedRoleBn': 'রিলিভার-৩', 'dutyCategory': 'Reliever Pool', 'dutyCategoryBn': 'রিলিভার কর্মী (বদলি দায়িত্ব)', 'auxiliaryResponsibilityBn': 'সপ্তাহে ৬ দিন ছুটিতে থাকা কর্মীদের পূর্ণাঙ্গ প্রাত্যহিক দায়িত্ব পালন'},
    {'sl': 22, 'name': 'Alema Khatun', 'nameBn': 'আলেমা খাতুন', 'employeeId': '760000169', 'floorKey': 'SQUAD_1', 'weeklyOff': 'Saturday', 'assignedRole': 'Deep Clean Squad 1', 'assignedRoleBn': 'সহায়ক ও বিশেষ পরিচ্ছন্নতাকর্মী-১ (গ্রাউন্ড–৫ম তলার সিঁড়ি, পানির ফিল্টার ও ছাদ)', 'dutyCategory': 'Deep Clean Squad', 'dutyCategoryBn': 'সহায়ক ও বিশেষ পরিচ্ছন্নতাকর্মী', 'auxiliaryResponsibilityBn': 'গ্রাউন্ড–৫ম তলার ২টি সচল সিঁড়ি (দিনে ২ বার), প্রতিদিন ১টি তলার ওয়াশরুমের জানালা ও এক্সজস্ট ফ্যান, পানির ফিল্টার, বৃহস্পতিবার ছাদ-১, মাসে ১ দিন ক্যান্টিন'},
    {'sl': 23, 'name': 'Ms. Mst. Sufia Begum', 'nameBn': 'মোসাঃ সুফিয়া বেগম', 'employeeId': '760000267', 'floorKey': 'SQUAD_2', 'weeklyOff': 'Saturday', 'assignedRole': 'Deep Clean Squad 2', 'assignedRoleBn': 'সহায়ক ও বিশেষ পরিচ্ছন্নতাকর্মী-২ (৬ষ্ঠ–১০ম তলার সিঁড়ি, ডাস্টবিন ও ছাদ)', 'dutyCategory': 'Deep Clean Squad', 'dutyCategoryBn': 'সহায়ক ও বিশেষ পরিচ্ছন্নতাকর্মী', 'auxiliaryResponsibilityBn': '৬ষ্ঠ–১০ম তলার ২টি সচল সিঁড়ি (দিনে ২ বার), প্রতিদিন ১টি তলার ওয়াশরুমের জানালা ও এক্সজস্ট ফ্যান, পানির ফিল্টার, বৃহস্পতিবার ছাদ-২, মাসে ১ দিন ক্যান্টিন'},
    {'sl': 24, 'name': 'Ms. Jarna Akter', 'nameBn': 'মোসাঃ ঝর্ণা আক্তার', 'employeeId': '760000270', 'floorKey': 'SQUAD_3', 'weeklyOff': 'Saturday', 'assignedRole': 'Deep Clean Squad 3', 'assignedRoleBn': 'সহায়ক ও বিশেষ পরিচ্ছন্নতাকর্মী-৩ (১১তম–১৫তম তলার সিঁড়ি, জরুরি বদলি ও ছাদ)', 'dutyCategory': 'Deep Clean Squad', 'dutyCategoryBn': 'সহায়ক ও বিশেষ পরিচ্ছন্নতাকর্মী', 'auxiliaryResponsibilityBn': '১১তম–১৫তম তলার ২টি সচল সিঁড়ি (দিনে ২ বার), প্রতিদিন ১টি তলার ওয়াশরুমের জানালা ও এক্সজস্ট ফ্যান, পানির ফিল্টার, বৃহস্পতিবার ছাদ-৩ ও ৪, মাসে ১ দিন ক্যান্টিন'},
]

DEFAULT_ROUTINES = [
    {'category': 'task1', 'timeRange': '07:30 - 09:00', 'timeRangeBn': 'সকাল ০৭:৩০ – ০৯:০০', 'duration': '1h 30m', 'durationBn': '১ ঘণ্টা ৩০ মিনিট', 'title': 'Task 1: Empty bins & buckets, sweep & mop corridor', 'titleBn': 'টাস্ক ১: ময়লার ঝুড়ি ও বালতি পরিষ্কার, করিডোর ঝাড়ু দেওয়া ও মোছা', 'details': 'Empty bins & buckets, sweep and mop full corridor & lift lobby, wipe water filter exterior.', 'detailsBn': 'নির্ধারিত তলার সকল ময়লার ঝুড়ি ও বালতি খালি করে পরিষ্কার করা, সম্পূর্ণ করিডোর ও লিফট লবি ঝাড়ু দেওয়া ও জীবাণুনাশক দিয়ে মোছা এবং পানির ফিল্টারের বাইরের অংশ মুছে পরিষ্কার রাখা।'},
    {'category': 'break', 'timeRange': '09:00 - 09:30', 'timeRangeBn': 'সকাল ০৯:০০ – ০৯:৩০', 'duration': '30m', 'durationBn': '৩০ মিনিট', 'title': 'Breakfast Break', 'titleBn': 'সকালের নাস্তার বিরতি', 'details': 'Scheduled morning breakfast break.', 'detailsBn': 'সকালের নাস্তার নির্ধারিত বিরতি।'},
    {'category': 'task2', 'timeRange': '09:30 - 11:30', 'timeRangeBn': 'সকাল ০৯:৩০ – ১১:৩০', 'duration': '2h', 'durationBn': '২ ঘণ্টা', 'title': 'Task 2: Proper Cleaning of 2 Washroom Zones', 'titleBn': 'টাস্ক ২: ২টি ওয়াশরুম জোন প্রোপার ক্লিনিং (হারপিক ও ক্লিনিং ম্যাটেরিয়াল দিয়ে)', 'details': 'Clean toilets, bathrooms, ablution area, basins, mirrors & floors with approved chemicals.', 'detailsBn': 'তলার ২টি ওয়াশরুম জোনের সকল টয়লেট, বাথরুম, অজুখানা, বেসিন, আয়না ও মেঝে হারপিক ও অনুমোদিত পরিচ্ছন্নতা সামগ্রী দিয়ে ভালোভাবে পরিষ্কার করা।'},
    {'category': 'rooms', 'timeRange': '11:30 - 11:50', 'timeRangeBn': 'সকাল ১১:৩০ – ১১:৫০', 'duration': '20m', 'durationBn': '২০ মিনিট', 'title': '1st Room Clean (with balcony)', 'titleBn': '১ম কক্ষ পরিষ্কার (বারান্দাসহ ঝাড়ু দেওয়া ও মোছা)', 'details': 'Clean 1st scheduled room (max 20 min), subject to resident/staff presence.', 'detailsBn': 'মাসিক সূচি অনুযায়ী নির্ধারিত ১ম কক্ষটি বারান্দাসহ ঝাড়ু দেওয়া ও মোছা (সর্বোচ্চ ২০ মিনিট)। কক্ষে আবাসিক ছাত্রী বা হল কর্তৃপক্ষের প্রতিনিধি উপস্থিত থাকা সাপেক্ষে।'},
    {'category': 'washroom_check', 'timeRange': '11:50 - 12:00', 'timeRangeBn': 'সকাল ১১:৫০ – ১২:০০', 'duration': '10m (Check-1)', 'durationBn': '১০ মিনিট (মধ্যবর্তী সময়-১)', 'title': 'Washroom Check (1st), Shoe Rack or Urgent Task', 'titleBn': 'ওয়াশরুম জোন পর্যবেক্ষণ (১ম বার), জুতার র‍্যাক পরিষ্কার বা জরুরি কাজ', 'details': 'Inspect both washroom zones, wipe shoe rack exteriors or handle urgent tasks.', 'detailsBn': 'বাড়তি ৩০ মিনিটের ১ম ১০ মিনিট: ২টি ওয়াশরুম জোন ঘুরে দেখা (অপরিষ্কার থাকলে পরিষ্কার করা), নির্ধারিত জুতার র‍্যাকের বাইরের অংশ মোছা (৫–১০ মিনিট) অথবা তাৎক্ষণিক জরুরি কাজ।'},
    {'category': 'rooms', 'timeRange': '12:00 - 12:20', 'timeRangeBn': 'দুপুর ১২:০০ – ১২:২০', 'duration': '20m', 'durationBn': '২০ মিনিট', 'title': '2nd Room Clean (with balcony)', 'titleBn': '২য় কক্ষ পরিষ্কার (বারান্দাসহ ঝাড়ু দেওয়া ও মোছা)', 'details': 'Clean 2nd scheduled room (max 20 min).', 'detailsBn': 'মাসিক সূচি অনুযায়ী নির্ধারিত ২য় কক্ষটি বারান্দাসহ ঝাড়ু দেওয়া ও মোছা (সর্বোচ্চ ২০ মিনিট)।'},
    {'category': 'washroom_check', 'timeRange': '12:20 - 12:30', 'timeRangeBn': 'দুপুর ১২:২০ – ১২:৩০', 'duration': '10m (Check-2)', 'durationBn': '১০ মিনিট (মধ্যবর্তী সময়-২)', 'title': 'Washroom Check (2nd), Shoe Rack or Urgent Task', 'titleBn': 'ওয়াশরুম জোন পর্যবেক্ষণ (২য় বার), জুতার র‍্যাক পরিষ্কার বা জরুরি কাজ', 'details': 'Re-inspect washroom zones & shoe racks.', 'detailsBn': 'বাড়তি ৩০ মিনিটের ২য় ১০ মিনিট: ওয়াশরুম জোন পুনরায় দেখা, নির্ধারিত জুতার র‍্যাকের বাইরের অংশ পরিষ্কার করা অথবা জরুরি কাজ সম্পন্ন করা।'},
    {'category': 'rooms', 'timeRange': '12:30 - 12:50', 'timeRangeBn': 'দুপুর ১২:৩০ – ১২:৫০', 'duration': '20m', 'durationBn': '২০ মিনিট', 'title': '3rd Room Clean (with balcony)', 'titleBn': '৩য় কক্ষ পরিষ্কার (বারান্দাসহ ঝাড়ু দেওয়া ও মোছা)', 'details': 'Clean 3rd scheduled room (max 20 min).', 'detailsBn': 'মাসিক সূচি অনুযায়ী নির্ধারিত ৩য় কক্ষটি বারান্দাসহ ঝাড়ু দেওয়া ও মোছা (সর্বোচ্চ ২০ মিনিট)।'},
    {'category': 'washroom_check', 'timeRange': '12:50 - 01:00', 'timeRangeBn': 'দুপুর ১২:৫০ – ০১:০০', 'duration': '10m (Check-3)', 'durationBn': '১০ মিনিট (মধ্যবর্তী সময়-৩)', 'title': 'Pre-Lunch Washroom Check (3rd) & Maintenance Watch', 'titleBn': 'দুপুরের বিরতির পূর্বে ওয়াশরুম জোন পর্যবেক্ষণ (৩য় বার) ও জরুরি কাজ', 'details': 'Inspect washrooms before lunch & supervise ongoing maintenance.', 'detailsBn': 'বাড়তি ৩০ মিনিটের ৩য় ১০ মিনিট: দুপুরের বিরতিতে যাওয়ার পূর্বে ২টি ওয়াশরুম জোন দেখা (প্রয়োজনে পরিষ্কার করা) এবং রক্ষণাবেক্ষণ কাজ চলমান থাকলে তদারকি করা।'},
    {'category': 'break', 'timeRange': '01:00 - 02:00', 'timeRangeBn': 'দুপুর ০১:০০ – ০২:০০', 'duration': '1h', 'durationBn': '১ ঘণ্টা', 'title': 'Prayer & Lunch Break', 'titleBn': 'নামাজ ও দুপুরের খাবারের বিরতি', 'details': 'Scheduled prayer & lunch break.', 'detailsBn': 'যোহরের নামাজ আদায় ও দুপুরের খাবারের নির্ধারিত বিরতি।'},
    {'category': 'afternoon', 'timeRange': '02:00 - 02:40', 'timeRangeBn': 'দুপুর ০২:০০ – ০২:৪০', 'duration': '40m', 'durationBn': '৪০ মিনিট', 'title': 'Washroom Round 2: Water Wash & Wiper Dry', 'titleBn': 'ওয়াশরুম ২য় রাউন্ড: শুধু পানি দিয়ে ধোয়া', 'details': 'Water-wash both washroom zones and squeegee dry.', 'detailsBn': 'তলার ২টি ওয়াশরুম জোন (টয়লেট, অজুখানা, বেসিন ও মেঝে) ২য় পর্যায়ে শুধু পানি দিয়ে ধুয়ে ও ওয়াইপার টেনে শুকনো রাখা।'},
    {'category': 'afternoon', 'timeRange': '02:40 - 03:10', 'timeRangeBn': 'দুপুর ০২:৪০ – ০৩:১০', 'duration': '30m', 'durationBn': '৩০ মিনিট', 'title': 'Corridor Round 2: Empty Bins & Re-Sweep', 'titleBn': 'করিডোর ২য় রাউন্ড: ঝুড়ি-বালতি খালি করা ও করিডোর ঝাড়ু দেওয়া', 'details': 'Empty bins & re-sweep corridor.', 'detailsBn': 'করিডোরের ময়লার ঝুড়ি ও বালতি পুনরায় খালি করা এবং সম্পূর্ণ করিডোর ২য় বার ঝাড়ু দেওয়া।'},
    {'category': 'star_room', 'timeRange': '03:10 - 04:00', 'timeRangeBn': 'বিকাল ০৩:১০ – ০৪:০০', 'duration': '50m', 'durationBn': '৫০ মিনিট', 'title': '★ Star Room: All Fans & Windows + Floor & Balcony', 'titleBn': 'বিকালে ১টি কক্ষ (★ তারকা চিহ্নিত): সব ফ্যান ও জানালা পরিষ্কার, বারান্দাসহ ঝাড়ু ও মোছা', 'details': 'Clean all ceiling fans & windows of ★ room + sweep & mop floor and balcony.', 'detailsBn': 'মাসিক সূচিতে তারকা (★) চিহ্নিত ১টি কক্ষের সকল সিলিং ফ্যান ও জানালা পরিষ্কার করা এবং বারান্দাসহ সম্পূর্ণ মেঝে ঝাড়ু দেওয়া ও মোছা।'},
    {'category': 'closing', 'timeRange': '04:00 - 04:30', 'timeRangeBn': 'বিকাল ০৪:০০ – ০৪:৩০', 'duration': '30m', 'durationBn': '৩০ মিনিট', 'title': 'Closing: Final Washroom Check, Store Tools & Report', 'titleBn': 'দিনের শেষে: ওয়াশরুম জোন পর্যবেক্ষণ, সরঞ্জাম ধুয়ে গুছিয়ে রাখা ও সুপারভাইজারকে রিপোর্ট', 'details': 'Final washroom check, wash & store tools, and report to Supervisor.', 'detailsBn': 'ছুটির পূর্বে ২টি ওয়াশরুম জোন চূড়ান্ত পর্যবেক্ষণ করা, ঝাড়ু, মপ ও বালতি ধুয়ে নির্ধারিত স্থানে গুছিয়ে রাখা এবং সুপারভাইজারের নিকট প্রতিদিনের কাজের রিপোর্ট প্রদান করা।'},
]

DEFAULT_AUXILIARY = [
    {'id': 'aux-1', 'taskTitle': '1. Stairway Cleaning (2 Active Stairs/Floor)', 'taskTitleBn': '১. সিঁড়ি পরিষ্কার (প্রতি তলার ২টি সচল সিঁড়ি)', 'frequency': 'Daily (AM sweep/mop, PM sweep)', 'frequencyBn': 'প্রতিদিন: সকালে ঝাড়ু ও মোছা, দুপুরে আবার ঝাড়ু', 'duration': '30m/floor AM, 15m PM', 'durationBn': 'এক পাশের এক তলা ১৫ মিনিট → প্রতি তলা ৩০ মিনিট (দ্বিতীয় রাউন্ডে ১৫ মিনিট)', 'timeSlot': '07:30–11:00 & 02:00+', 'timeSlotBn': 'সকাল ০৭:৩০–০৯:০০ ও ০৯:৩০–১০:৩০/১১:০০ এবং দুপুর ০২:০০ হতে', 'assignedStaff': 'Squad 1, 2 & 3', 'assignedStaffBn': 'সহায়ক কর্মী-১ (গ্রাউন্ড–৫ম), সহায়ক কর্মী-২ (৬ষ্ঠ–১০ম), সহায়ক কর্মী-৩ (১১তম–১৫তম)', 'floorsOrZones': '2 active stairs; closed 3rd stair Thu', 'floorsOrZonesBn': 'সকল তলার ২টি সচল সিঁড়ি, ল্যান্ডিং ও রেলিং; বন্ধ (৩য়) সিঁড়ি সপ্তাহে ১ দিন (বৃহস্পতিবার)', 'verificationMethod': 'Supervisor Surprise Check', 'verificationMethodBn': 'সুপারভাইজারের আকস্মিক পরিদর্শন'},
    {'id': 'aux-2', 'taskTitle': '2. Common Dustbin Area Wash', 'taskTitleBn': '২. কমন ডাস্টবিন এলাকা ধুয়ে পরিষ্কার', 'frequency': '2x/week (Sun & Wed)', 'frequencyBn': 'সপ্তাহে ২ দিন (রবিবার ও বুধবার)', 'duration': '300 man-min (3 x 100m)', 'durationBn': 'মোট ৩০০ কর্ম-মিনিট → ৩ জন × ১০০ মিনিট', 'timeSlot': '09:30 – 11:10 AM', 'timeSlotBn': 'সকাল ০৯:৩০ – ১১:১০', 'assignedStaff': 'Exterior Front, Exterior Back & Ground Floor', 'assignedStaffBn': 'সামনের অংশের কর্মী, পেছনের অংশের কর্মী ও গ্রাউন্ড ফ্লোরের কর্মী', 'floorsOrZones': 'All outdoor common dustbins (8–10)', 'floorsOrZonesBn': 'ভবনের বাইরের সকল কমন ডাস্টবিন (৮–১০টি) ও চারপাশ', 'verificationMethod': 'Supervisor Signature (10:50–11:10)', 'verificationMethodBn': 'সুপারভাইজারের স্বাক্ষর (সকাল ১০:৫০–১১:১০)'},
    {'id': 'aux-3', 'taskTitle': '3. Washroom Windows & Exhaust Fans', 'taskTitleBn': '৩. ওয়াশরুম জোনের জানালা ও এক্সজস্ট ফ্যান', 'frequency': '1x/week per floor', 'frequencyBn': 'প্রতি তলায় সপ্তাহে ১ বার', 'duration': '40–60 min/floor', 'durationBn': 'প্রতি তলায় ৪০–৬০ মিনিট', 'timeSlot': '10:30–11:30 or 11:00–12:00', 'timeSlotBn': 'সহায়ক কর্মী-১: ১১:০০–১২:০০ | সহায়ক কর্মী-২ ও ৩: ১০:৩০–১১:৩০', 'assignedStaff': 'Squad 1, 2 & 3 (own floor zones)', 'assignedStaffBn': 'সহায়ক কর্মী-১, ২ ও ৩ (নিজ নিজ তলার অংশ)', 'floorsOrZones': '1 floor/day rotating', 'floorsOrZonesBn': 'নিজের কাজের দিনগুলোতে প্রতিদিন একটি তলা, পালাক্রমে', 'verificationMethod': 'Supervisor Inspection', 'verificationMethodBn': 'সুপারভাইজারের পরিদর্শন'},
    {'id': 'aux-4', 'taskTitle': '4. Water Filter Exteriors', 'taskTitleBn': '৪. পানির ফিল্টারের বাইরের অংশ', 'frequency': 'Daily', 'frequencyBn': 'প্রতিদিন', 'duration': '5 min/floor', 'durationBn': 'প্রতি তলায় ৫ মিনিট', 'timeSlot': '12:30 – 01:00 PM', 'timeSlotBn': 'দুপুর ১২:৩০ – ০১:০০', 'assignedStaff': 'Squad 1, 2 & 3 (own zones)', 'assignedStaffBn': 'সহায়ক কর্মী-১, ২ ও ৩ (নিজ নিজ তলার অংশ)', 'floorsOrZones': 'Ground to Top Floor', 'floorsOrZonesBn': 'গ্রাউন্ড ফ্লোর হতে ১৫তম তলা', 'verificationMethod': 'Supervisor Inspection', 'verificationMethodBn': 'সুপারভাইজারের পরিদর্শন'},
    {'id': 'aux-5', 'taskTitle': '5. Exterior Front & Back Grounds', 'taskTitleBn': '৫. হলের বাইরের সামনের ও পেছনের অংশ', 'frequency': 'Daily (2 rounds)', 'frequencyBn': 'প্রতিদিন', 'duration': '2 rounds', 'durationBn': 'রুটিন অনুযায়ী ২ রাউন্ড', 'timeSlot': '07:30 AM – 04:30 PM', 'timeSlotBn': 'সকাল ০৭:৩০ – বিকাল ০৪:৩০', 'assignedStaff': 'Exterior Front & Back', 'assignedStaffBn': 'সামনের অংশের কর্মী ও পেছনের অংশের কর্মী', 'floorsOrZones': 'Garden, gates, walkways & drains', 'floorsOrZonesBn': 'বাগান, মূল ফটক, হাঁটার পথ, পেছনের প্রাঙ্গণ ও ড্রেন', 'verificationMethod': 'Supervisor Surprise Check', 'verificationMethodBn': 'সুপারভাইজারের আকস্মিক পরিদর্শন'},
    {'id': 'aux-6', 'taskTitle': '6. Roof Cleaning', 'taskTitleBn': '৬. ছাদ পরিষ্কার', 'frequency': 'Weekly (Thursday)', 'frequencyBn': 'সপ্তাহে ১ দিন (বৃহস্পতিবার)', 'duration': '40 min', 'durationBn': '৪০ মিনিট', 'timeSlot': '03:15 – 04:10 PM', 'timeSlotBn': 'বিকাল ০৩:১৫ – ০৪:১০', 'assignedStaff': 'Squad 1 (Roof-1), Squad 2 (Roof-2), Squad 3 (Roof-3&4)', 'assignedStaffBn': 'সহায়ক কর্মী-১ (ছাদ-১), সহায়ক কর্মী-২ (ছাদ-২), সহায়ক কর্মী-৩ (ছাদ-৩ ও ৪)', 'floorsOrZones': 'Building roofs & drains', 'floorsOrZonesBn': 'ভবনের ছাদ ও পানি নামার পথ', 'verificationMethod': 'Supervisor Signature', 'verificationMethodBn': 'সুপারভাইজারের স্বাক্ষর'},
    {'id': 'aux-7', 'taskTitle': '7. Hall Canteen Deep Clean', 'taskTitleBn': '৭. হলের ক্যান্টিন পরিষ্কার', 'frequency': 'Monthly (1st Sunday)', 'frequencyBn': 'মাসে ১ দিন (মেয়াদের প্রথম রবিবার)', 'duration': '1 hour', 'durationBn': '১ ঘণ্টা', 'timeSlot': '02:00 – 03:00 PM', 'timeSlotBn': 'দুপুর ০২:০০ – ০৩:০০', 'assignedStaff': 'Squad 1, 2, 3 & Exterior Front', 'assignedStaffBn': 'সহায়ক কর্মী-১, ২, ৩ এবং সামনের অংশের কর্মী', 'floorsOrZones': 'Canteen dining, basins, windows & fans', 'floorsOrZonesBn': 'ক্যান্টিনের ডাইনিং, হাত ধোয়ার বেসিন, জানালা ও ফ্যান', 'verificationMethod': 'Canteen & Hall Supervisor Sign', 'verificationMethodBn': 'ক্যান্টিন ও হল সুপারভাইজারের স্বাক্ষর'},
]


def build_default_role_routines(floor_posts, has_ext=True, squad_count=3):
    """Generate Role_Weekday_Routines rows dynamically for any hall configuration."""
    rows = []
    seq = 10

    def add(rk, day_en, time_bn, time_en, work_bn, work_en):
        nonlocal seq
        rows.append({
            'sequence': seq, 'role_key': rk, 'day_en': day_en,
            'time_bn': time_bn, 'time_en': time_en,
            'work_bn': work_bn, 'work_en': work_en,
        })
        seq += 10

    # Ground Floor
    add('G', 'All', '০৭:৩০–০৯:০০', '07:30–09:00', 'টাস্ক ১: মূল প্রবেশপথের লবি ও করিডোরের ময়লার ঝুড়ি ও বালতি পরিষ্কার, মেঝে ঝাড়ু দেওয়া ও মোছা', 'Task 1: Empty lobby/corridor bins & buckets, sweep & mop floors')
    add('G', 'All', '০৯:০০–০৯:৩০', '09:00–09:30', 'নাস্তার বিরতি', 'Breakfast Break')
    add('G', 'All', '০৯:৩০–১১:৩০', '09:30–11:30', 'টাস্ক ২: ২টি ওয়াশরুম জোন ও অজুখানা হারপিক ও পরিচ্ছন্নতা সামগ্রী দিয়ে পরিষ্কার', 'Task 2: Clean 2 washroom zones & ablution area with Harpic & supplies')
    add('G', 'All', '১১:৩০–০১:০০', '11:30–01:00', 'মাসিক সূচির ৩টি কক্ষ — প্রতিটি ২০ মিনিট; প্রতিটির পর ১০ মিনিট ওয়াশরুম জোন দেখা', '3 scheduled common rooms (20m each) + 10m washroom check after each')
    add('G', 'All', '০১:০০–০২:০০', '01:00–02:00', 'নামাজ ও দুপুরের খাবারের বিরতি', 'Prayer & Lunch Break')
    add('G', 'All', '০২:০০–০৩:১০', '02:00–03:10', '২টি ওয়াশরুম জোন শুধু পানি দিয়ে ধোয়া এবং করিডোর আবার ঝাড়ু দেওয়া ও ঝুড়ি খালি করা', 'Water-wash 2 washroom zones, re-sweep corridor & empty bins')
    add('G', 'All', '০৩:১০–০৪:০০', '03:10–04:00', 'মাসিক সূচিতে ★ থাকলে সেই হলের সকল ফ্যান ও জানালা পরিষ্কার ও মেঝে মোছা; ★ না থাকলে কমন হলগুলো আবার ঝাড়ু দেওয়া', 'If ★ room today: clean all fans, windows & mop; else tidy common halls')
    add('G', 'All', '০৪:০০–০৪:৩০', '04:00–04:30', 'ওয়াশরুম জোন শেষবার দেখা, সরঞ্জাম ধুয়ে গুছিয়ে রাখা ও সুপারভাইজারকে জানানো', 'Final washroom check, store tools & report to Supervisor')
    for wd in ('Sunday', 'Wednesday'):
        add('G', wd, '০৯:৩০–১১:১০', '09:30–11:10', 'কমন ডাস্টবিন এলাকা ধুয়ে পরিষ্কার — সামনের ও পেছনের অংশের কর্মীর সাথে', 'Common Dustbin Area Wash — jointly with Exterior Front & Back cleaners')
        add('G', wd, '১১:১০–০১:০০', '11:10–01:00', 'টাস্ক ২: ২টি ওয়াশরুম জোন ও অজুখানা হারপিক ও পরিচ্ছন্নতা সামগ্রী দিয়ে পরিষ্কার', 'Task 2: Clean 2 washroom zones & ablution area')
        add('G', wd, '০২:০০–০৩:২০', '02:00–03:20', '৪টি কমন হল (কমন স্পেস, স্টাডি, নামাজ ও টিভি রুম) ঝাড়ু ও মোছা; মাঝে ১০মি ওয়াশরুম দেখা (এদিন ★ নেই)', 'Sweep & mop all 4 Common Halls + 10m washroom check (no ★ today)')
        add('G', wd, '০৩:২০–০৪:০০', '03:20–04:00', '২টি ওয়াশরুম জোন পানি দিয়ে ধোয়া এবং করিডোর আবার ঝাড়ু দেওয়া', 'Water-wash 2 washroom zones & re-sweep corridor')

    # Floor 1
    add('1', 'All', '০৭:৩০–০৯:০০', '07:30–09:00', 'টাস্ক ১: করিডোরের ময়লার ঝুড়ি ও বালতি পরিষ্কার, ঝাড়ু ও মোছা এবং ৪টি অফিসের সামনের লবি পরিষ্কার', 'Task 1: Corridor bins/buckets, sweep & mop + 4 office front lobbies')
    add('1', 'All', '০৯:০০–০৯:৩০', '09:00–09:30', 'নাস্তার বিরতি', 'Breakfast Break')
    add('1', 'All', '০৯:৩০–১১:৩০', '09:30–11:30', 'টাস্ক ২: ২টি ওয়াশরুম জোন হারপিক ও পরিচ্ছন্নতা সামগ্রী দিয়ে পরিষ্কার', 'Task 2: Proper cleaning of 2 washroom zones')
    add('1', 'All', '১১:৩০–১১:৫০', '11:30–11:50', 'মাসিক সূচির ১টি আবাসিক কক্ষ বারান্দাসহ ঝাড়ু দেওয়া ও মোছা', '1 scheduled residential room (sweep & mop including balcony)')
    add('1', 'All', '১১:৫০–১২:০০', '11:50–12:00', 'ওয়াশরুম জোন দেখা', 'Washroom check (1st)')
    add('1', 'All', '১২:০০–১২:২০', '12:00–12:20', 'অফিস-১০১ ও অফিস-১০২ ঝাড়ু দেওয়া, মোছা ও আসবাবপত্র পরিষ্কার', 'Office-101 & Office-102 sweep, mop & furniture wipe')
    add('1', 'All', '১২:২০–১২:৩০', '12:20–12:30', 'ওয়াশরুম জোন দেখা ও জরুরি কাজ', 'Washroom check (2nd) & urgent task')
    add('1', 'All', '১২:৩০–১২:৫০', '12:30–12:50', 'অফিস-১০৩, অফিস-১০৪ ও লবি ঝাড়ু দেওয়া, মোছা ও কাচের দরজা পরিষ্কার', 'Office-103, Office-104 & Lobby sweep, mop & glass doors')
    add('1', 'All', '১২:৫০–০১:০০', '12:50–01:00', 'ওয়াশরুম জোন দেখা এবং রক্ষণাবেক্ষণ কাজ চললে তদারকি', 'Washroom check (3rd) & maintenance supervision')
    add('1', 'All', '০১:০০–০২:০০', '01:00–02:00', 'নামাজ ও দুপুরের খাবারের বিরতি', 'Prayer & Lunch Break')
    add('1', 'All', '০২:০০–০৩:১০', '02:00–03:10', 'ওয়াশরুম জোন পানি দিয়ে ধোয়া এবং করিডোরের ঝুড়ি খালি করা ও আবার ঝাড়ু দেওয়া', 'Water-wash washrooms & re-sweep corridor')
    add('1', 'All', '০৩:১০–০৪:০০', '03:10–04:00', '★ চিহ্নিত ১টি আবাসিক কক্ষের সকল ফ্যান ও জানালা পরিষ্কার এবং বারান্দাসহ মেঝে ঝাড়ু ও মোছা', '★ Star residential room: fans, windows, floor & balcony')
    add('1', 'All', '০৪:০০–০৪:৩০', '04:00–04:30', 'ওয়াশরুম জোন শেষবার দেখা, সরঞ্জাম ধুয়ে গুছিয়ে রাখা ও সুপারভাইজারকে জানানো', 'Final washroom check, store tools & report')

    if has_ext:
        for rk, lbl_bn, lbl_en, t1_bn, t1_en, t2_bn, t2_en, t3_bn, t3_en in [
            ('EXT_FRONT', 'সামনের অংশ', 'Front Zone',
             'হলের সামনের বাগান, মূল ফটক ও চলাচলের পথ ঝাড়ু দেওয়া ও আবর্জনা সরানো', 'Sweep garden, main gate & front walkways',
             'নিরাপত্তা কক্ষ সংলগ্ন ওয়াশরুম, মূল ফটক, পার্কিং ও হাঁটার পথ পানি দিয়ে ধোয়া', 'Wash security washroom, main gate, parking & paths',
             'বাইরের ল্যাম্পপোস্ট, নামফলক, মূল ফটকের গ্রিল এবং নিরাপত্তা কক্ষের জানালা ও ফ্যান পরিষ্কার', 'Clean lampposts, nameplates, main gate grill & security room fan/windows'),
            ('EXT_BACK', 'পেছনের অংশ', 'Back Zone',
             'হলের পেছনের প্রাঙ্গণ ও ড্রেনের পাশের পথ ঝাড়ু দেওয়া ও আবর্জনা সরানো', 'Sweep back yard & drain-side paths',
             'পেছনের প্রাঙ্গণের হাঁটার পথ ও ড্রেনের মুখ পানি দিয়ে ধোয়া', 'Wash back yard paths & drain openings',
             'পেছনের ফটকের গ্রিল, ড্রেনের ঢাকনা ও দেয়ালের নিচের অংশ পরিষ্কার', 'Clean back gate grill, drain covers & lower wall'),
        ]:
            add(rk, 'All', '০৭:৩০–০৯:০০', '07:30–09:00', t1_bn, t1_en)
            add(rk, 'All', '০৯:০০–০৯:৩০', '09:00–09:30', 'নাস্তার বিরতি', 'Breakfast Break')
            add(rk, 'All', '০৯:৩০–১০:৩০', '09:30–10:30', f'{lbl_bn}র ড্রেন ও সীমানাপ্রাচীর সংলগ্ন পথ পরিষ্কার', f'{lbl_en} drains & boundary wall path')
            add(rk, 'All', '১০:৩০–১১:৩০', '10:30–11:30', t2_bn, t2_en)
            add(rk, 'All', '১১:৩০–০১:০০', '11:30–01:00', 'কমন ডাস্টবিনের চারপাশের ময়লা সরানো, ব্লিচিং পাউডার ছিটানো ও বসার স্থান পরিষ্কার', 'Clear common dustbin perimeter, apply bleaching powder & clean outdoor seating')
            add(rk, 'All', '০১:০০–০২:০০', '01:00–02:00', 'নামাজ ও দুপুরের খাবারের বিরতি', 'Prayer & Lunch Break')
            add(rk, 'All', '০২:০০–০৩:১০', '02:00–03:10', f'{lbl_bn} দ্বিতীয়বার ঝাড়ু দেওয়া এবং ডাস্টবিনের ঢাকনা দেখা', f'{lbl_en} 2nd sweep & check dustbin lids')
            add(rk, 'All', '০৩:১০–০৪:০০', '03:10–04:00', t3_bn, t3_en)
            add(rk, 'All', '০৪:০০–০৪:৩০', '04:00–04:30', 'সরঞ্জাম ধুয়ে গুছিয়ে রাখা ও সুপারভাইজারকে জানানো', 'Store tools & report to Supervisor')
            for wd in ('Sunday', 'Wednesday'):
                add(rk, wd, '০৯:৩০–১১:১০', '09:30–11:10', 'কমন ডাস্টবিন এলাকা ধুয়ে পরিষ্কার — অন্য বাইরের কর্মী ও গ্রাউন্ড ফ্লোরের কর্মীর সাথে', 'Common Dustbin Area Wash — with other Exterior & Ground cleaners')
                add(rk, wd, '১১:১০–১১:৩০', '11:10–11:30', f'{lbl_bn}র হাঁটার পথে পানি ছিটিয়ে ঝাড়ু দেওয়া', f'Sprinkle water & sweep {lbl_en} walkways')

    # Squads split dynamically across floor_posts
    chunk = max(1, (len(floor_posts) + max(1, squad_count) - 1) // max(1, squad_count))
    for s_i in range(1, squad_count + 1):
        rk = f'SQUAD_{s_i}'
        slc = floor_posts[(s_i - 1) * chunk: s_i * chunk]
        six = len(slc) >= 6
        z_bn = f"{slc[0].name_bn or slc[0].name}–{slc[-1].name_bn or slc[-1].name}" if slc else 'নির্ধারিত তলা'
        z_en = f"{slc[0].name}–{slc[-1].name}" if slc else 'Assigned Floors'
        half = max(1, len(slc) // 2)
        p1_bn = ', '.join(p.name_bn or p.name for p in slc[:half])
        p2_bn = ', '.join(p.name_bn or p.name for p in slc[half:]) or p1_bn
        p1_en = ', '.join(p.name for p in slc[:half])
        p2_en = ', '.join(p.name for p in slc[half:]) or p1_en
        roof_bn = 'ছাদ-৩ ও ছাদ-৪' if (squad_count == 3 and s_i == 3) else f'ছাদ-{to_bn_num(s_i)}'
        roof_en = 'Roof-3 & 4' if (squad_count == 3 and s_i == 3) else f'Roof-{s_i}'

        add(rk, 'All', '০৭:৩০–০৯:০০', '07:30–09:00', f'সিঁড়ি ঝাড়ু দেওয়া ও মোছা (দুই পাশ): {p1_bn} — প্রতি তলা ৩০ মিনিট', f'Stairs sweep & mop (both sides): {p1_en} — 30 min/floor')
        add(rk, 'All', '০৯:০০–০৯:৩০', '09:00–09:30', 'নাস্তার বিরতি', 'Breakfast Break')
        add(rk, 'All', '০৯:৩০–১১:০০' if six else '০৯:৩০–১০:৩০', '09:30–11:00' if six else '09:30–10:30', f'সিঁড়ি ঝাড়ু দেওয়া ও মোছা (দুই পাশ): {p2_bn} — প্রতি তলা ৩০ মিনিট', f'Stairs sweep & mop (both sides): {p2_en} — 30 min/floor')
        add(rk, 'All', '১২:০০–১২:৩০' if six else '১১:৩০–১২:৩০', '12:00–12:30' if six else '11:30–12:30', f'আজকের তলার করিডোরের জানালা ও অগ্নিনির্বাপক বক্স মোছা ({z_bn})', f'Wipe corridor windows & fire extinguisher boxes ({z_en})')
        add(rk, 'All', '১২:৩০–০১:০০', '12:30–01:00', f'{z_bn}র পানির ফিল্টারের বাইরের অংশ মোছা ও চারপাশ শুকনো রাখা', f'Wipe water filter exteriors ({z_en})')
        add(rk, 'All', '০১:০০–০২:০০', '01:00–02:00', 'নামাজ ও দুপুরের খাবারের বিরতি', 'Prayer & Lunch Break')
        add(rk, 'All', '০২:০০–০৩:৩০' if six else '০২:০০–০৩:১৫', '02:00–03:30' if six else '02:00–03:15', f'সিঁড়ি দ্বিতীয়বার শুধু ঝাড়ু দেওয়া: {z_bn} — প্রতি তলা ১৫ মিনিট', f'Stairs Round 2 (sweep only): {z_en} — 15 min/floor')
        add(rk, 'All', '০৩:৩০–০৪:০০' if six else '০৩:১৫–০৪:০০', '03:30–04:00' if six else '03:15–04:00', 'সুপারভাইজারের নির্দেশে তলার কর্মীর ভারী কাজে সহায়তা বা অনুপস্থিত কর্মীর তলা', 'Assist floor cleaner or cover unexpected absence per Supervisor')
        add(rk, 'All', '০৪:০০–০৪:৩০', '04:00–04:30', 'সিঁড়ি শেষবার দেখা, সরঞ্জাম ধুয়ে গুছিয়ে রাখা ও সুপারভাইজারকে জানানো', 'Final stair check, store tools & report')
        for idx, wd in enumerate(('Saturday', 'Sunday', 'Monday', 'Tuesday', 'Wednesday', 'Thursday')):
            ts_bn = '১১:০০–১২:০০' if six else '১০:৩০–১১:৩০'
            ts_en = '11:00–12:00' if six else '10:30–11:30'
            if idx < len(slc):
                add(rk, wd, ts_bn, ts_en, f'আজকের তলা: {slc[idx].name_bn or slc[idx].name} — ২টি ওয়াশরুম জোনের জানালা ও এক্সজস্ট ফ্যান পরিষ্কার', f"Today's Floor ({slc[idx].name}): Clean 2 washroom zones' windows & exhaust fans")
            else:
                add(rk, wd, ts_bn, ts_en, f'বন্ধ (৩য়) সিঁড়ি ঝাড়ু দেওয়া ও মাকড়সার জাল সরানো: {z_bn}', f'Sweep closed (3rd) stair & remove cobwebs ({z_en})')
        if six:
            add(rk, 'Thursday', '১২:০০–১২:৩০', '12:00–12:30', f'বন্ধ (৩য়) সিঁড়ি ঝাড়ু দেওয়া: {z_bn}', f'Sweep closed (3rd) stair ({z_en})')
        add(rk, 'Thursday', '০৩:৩০–০৪:১০' if six else '০৩:১৫–০৩:৫৫', '03:30–04:10' if six else '03:15–03:55', f'{roof_bn} পরিষ্কার ও পানি নামার পথ খোলা রাখা', f'Clean {roof_en} & clear drains')
        add(rk, 'Thursday', '০৪:১০–০৪:৩০' if six else '০৩:৫৫–০৪:০০', '04:10–04:30' if six else '03:55–04:00', 'সরঞ্জাম ধুয়ে গুছিয়ে রাখা / ছাদের দরজা বন্ধ করা', 'Store tools / lock roof door & report')

    # Reliever generic routine
    add('REL', 'All', '০৭:৩০–০৯:০০', '07:30–09:00', 'সুপারভাইজারের কাছে হাজিরা দিয়ে যে তলার কর্মী অনুপস্থিত, সেই তলার টাস্ক ১', 'Report at 07:30; execute Task 1 on assigned relief floor')
    add('REL', 'All', '০৯:০০–০৯:৩০', '09:00–09:30', 'নাস্তার বিরতি', 'Breakfast Break')
    add('REL', 'All', '০৯:৩০–০১:০০', '09:30–01:00', 'অনুপস্থিত কর্মীর তলার রুটিন অনুযায়ী কাজ; কেউ অনুপস্থিত না থাকলে সুপারভাইজারের নির্দেশে ভারী কাজে সহায়তা', 'Follow relieved floor routine; assist heavy tasks if no relief')
    add('REL', 'All', '০১:০০–০২:০০', '01:00–02:00', 'নামাজ ও দুপুরের খাবারের বিরতি', 'Prayer & Lunch Break')
    add('REL', 'All', '০২:০০–০৪:০০', '02:00–04:00', 'একই তলার বিকালের রুটিন অথবা সুপারভাইজারের দেওয়া কাজ', 'Afternoon routine of relieved floor or Supervisor task')
    add('REL', 'All', '০৪:০০–০৪:৩০', '04:00–04:30', 'সরঞ্জাম ধুয়ে গুছিয়ে রাখা ও সুপারভাইজারকে জানানো', 'Store tools & report')

    # Supervisor 2-hour daily routine
    add('SUPERVISOR', 'All', '০৭:৩০–০৭:৫০', '07:30–07:50', 'হাজিরা যাচাই; কেউ অনুপস্থিত থাকলে রিলিভার বা সহায়ক কর্মীকে ওই তলায় পাঠানো (২০ মিনিট)', 'Roll call & attendance check; dispatch Reliever or Squad if absent (20m)')
    add('SUPERVISOR', 'All', '১১:৩০–১২:৪০', '11:30–12:40', 'আজকের পরিদর্শন তালিকার তলাগুলো ঘোরা: করিডোর, ২টি ওয়াশরুম জোন ও পরিষ্কার শেষ হওয়া ১টি কক্ষ দেখা এবং দরজার কার্ডে স্বাক্ষর (৭০ মিনিট)', 'Inspect group floors: corridor, 2 washrooms, 1 room & sign Door Cards (70m)')
    add('SUPERVISOR', 'All', '০৩:১০–০৩:৩০', '03:10–03:30', 'যেকোনো ২টি তলার সিঁড়ি ও বাইরের অংশ আকস্মিক পরিদর্শন (২০ মিনিট)', 'Surprise inspection of 2 floors stairs & exterior (20m)')
    add('SUPERVISOR', 'All', '০৪:১০–০৪:২০', '04:10–04:20', 'কর্মীদের রিপোর্ট নেওয়া, পরিদর্শন খাতায় লেখা ও সমস্যা থাকলে হল প্রশাসনকে জানানো (১০ মিনিট)', 'Collect daily reports, log register & escalate issues (10m)')
    for wd in ('Sunday', 'Wednesday'):
        add('SUPERVISOR', wd, '১০:৫০–১১:১০', '10:50–11:10', 'কমন ডাস্টবিন এলাকার কাজ যাচাই ও স্বাক্ষর (২০ মিনিট)', 'Verify & sign Common Dustbin Area wash (20m)')
        add('SUPERVISOR', wd, '১১:৩০–১২:২০', '11:30–12:20', 'আজকের পরিদর্শন তালিকার তলাগুলো ঘোরা (প্রতি তলায় ৭–৮ মিনিট) এবং দরজার কার্ডে স্বাক্ষর (৫০ মিনিট)', 'Inspect group floors (7–8m/floor) & sign Door Cards (50m)')
    add('SUPERVISOR', 'Thursday', '০৩:১০–০৩:৩০', '03:10–03:30', 'ছাদ পরিষ্কারের কাজ যাচাই (২০ মিনিট)', 'Verify weekly Roof cleaning (20m)')

    return rows


PREVIOUS_HISTORY_RASG2 = [
    ('2026-11-14', '2026-12-13', 1, 'Ms. Jarna Akter', '760000270', '2'),
    ('2026-11-14', '2026-12-13', 2, 'Ms. Mst. Sufia Begum', '760000267', '3'),
    ('2026-11-14', '2026-12-13', 3, 'Alema Khatun', '760000169', '4'),
    ('2026-11-14', '2026-12-13', 4, 'Moyna Khatun', '760000179', '5'),
    ('2026-11-14', '2026-12-13', 5, 'Monjuara Begum', '760000344', '6'),
    ('2026-11-14', '2026-12-13', 6, 'Aymala Khatun', '760000171', '7'),
    ('2026-11-14', '2026-12-13', 7, 'Sajuna Akter', '760000178', '8'),
    ('2026-11-14', '2026-12-13', 8, 'Mst. Mariom Khatun', '760000414', '9'),
    ('2026-11-14', '2026-12-13', 9, 'Asa Khatun Khokela', '760000323', '10'),
    ('2026-11-14', '2026-12-13', 10, 'Sabina Yasmin', '760000362', '11'),
    ('2026-11-14', '2026-12-13', 11, 'Mst. Munniara Khatun', '760000269', '12'),
    ('2026-11-14', '2026-12-13', 12, 'Ms. Mst. Aduri Khatun', '760000266', '13'),
    ('2026-11-14', '2026-12-13', 13, 'Ms. Mst. Mabia Khatun', '760000241', '14'),
    ('2026-11-14', '2026-12-13', 14, 'Fatema Akter', '760000187', '15'),
    ('2026-11-14', '2026-12-13', 15, 'Ms. Mst. Hana Akther', '760000219', '1'),
    ('2026-11-14', '2026-12-13', 16, 'Mst. Fatema Khatun', '760000361', 'G'),
    ('2026-11-14', '2026-12-13', 17, 'Eyasmin Begum', '760000084', 'EXT_FRONT'),
    ('2026-11-14', '2026-12-13', 18, 'Rulia Khatun', '760000177', 'EXT_BACK'),
    ('2026-11-14', '2026-12-13', 19, 'Mst. Mim', '760000199', 'REL_1'),
    ('2026-11-14', '2026-12-13', 20, 'Ms. Nasima Begum', '760000264', 'REL_2'),
    ('2026-11-14', '2026-12-13', 21, 'Shrifa Akter', '760000364', 'REL_3'),
    ('2026-11-14', '2026-12-13', 22, 'Soriya Begum', '760000168', 'SQUAD_1'),
    ('2026-11-14', '2026-12-13', 23, 'Ms. Taslima Khatun', '760000265', 'SQUAD_2'),
]


def _ensure_rasg2_hall(env):
    """Find an existing RASG-2 building in dsl.sl or create one cleanly with 16 levels."""
    Sl = env['dsl.sl']
    Level = env['dsl.level']
    hall = Sl.search([('name', 'ilike', 'RASG-2')], limit=1)
    if not hall:
        sh_type = env['dsl.sl.type'].search([('search_code', '=', 'SH')], limit=1)
        hall = Sl.create({
            'name': 'RASG-2 Girls Hall',
            'sl_type': 'female',
            'sl_type_id': sh_type.id if sh_type else False,
        })
    existing_levels = Level.search([('sl_id', '=', hall.id)])
    if not existing_levels:
        lvl_vals = [{
            'sl_id': hall.id,
            'name': 'Ground Floor',
            'floor_code': 'G',
            'floor_category': 'ground',
            'inspection_group': 'A',
        }]
        for i in range(1, 16):
            grp = 'A' if i <= 5 else ('B' if i <= 10 else 'C')
            lvl_vals.append({
                'sl_id': hall.id,
                'name': f'Floor {i}',
                'floor_code': str(i),
                'floor_category': 'floor_1' if i == 1 else 'residential',
                'inspection_group': grp,
            })
        Level.create(lvl_vals)
    return hall


def seed_generic_hall_defaults(env, hall, start_date='2026-12-14', end_date='2027-01-12', include_exterior=True, reliever_count=2, squad_count=1):
    """Onboard any dsl.sl hall with posts, default 14-slot routine, aux tasks, role routines & config."""
    Post = env['dsl.hall.cleaning.post']
    Config = env['dsl.hall.cleaning.config']
    Routine = env['dsl.hall.cleaning.routine']
    RoleRoutine = env['dsl.hall.cleaning.role.routine']
    Aux = env['dsl.hall.cleaning.auxiliary']
    Staff = env['dsl.hall.cleaning.staff']
    Schedule = env['dsl.hall.cleaning.schedule']
    SupLine = env['dsl.hall.cleaning.supervisor.line']

    posts = Post.sync_posts_from_hall(
        hall,
        include_exterior=include_exterior,
        reliever_count=reliever_count,
        squad_count=squad_count,
    )
    floor_posts = [p for p in posts if p.is_floor]

    if not Routine.search_count([('hall_id', '=', hall.id)]):
        Routine.create([{
            'hall_id': hall.id,
            'sequence': idx * 10,
            'time_range': r['timeRange'],
            'time_slot_bn': r['timeRangeBn'],
            'duration': r['duration'],
            'duration_bn': r['durationBn'],
            'title': r['title'],
            'task_title_bn': r['titleBn'],
            'details': r['details'],
            'task_detail_bn': r['detailsBn'],
            'category': r['category'],
        } for idx, r in enumerate(DEFAULT_ROUTINES, start=1)])

    if not Aux.search_count([('hall_id', '=', hall.id)]):
        Aux.create([{
            'hall_id': hall.id,
            'sequence': idx * 10,
            'code': a['id'],
            'task_title': a['taskTitle'],
            'task_title_bn': a['taskTitleBn'],
            'frequency': a['frequency'],
            'frequency_bn': a['frequencyBn'],
            'duration': a['duration'],
            'duration_bn': a['durationBn'],
            'time_slot': a['timeSlot'],
            'time_slot_bn': a['timeSlotBn'],
            'assigned_staff': a['assignedStaff'],
            'assigned_staff_bn': a['assignedStaffBn'],
            'floors_or_zones': a['floorsOrZones'],
            'floors_or_zones_bn': a['floorsOrZonesBn'],
            'verification_method': a['verificationMethod'],
            'verification_method_bn': a['verificationMethodBn'],
        } for idx, a in enumerate(DEFAULT_AUXILIARY, start=1)])

    if not RoleRoutine.search_count([('hall_id', '=', hall.id)]):
        rr_vals = build_default_role_routines(floor_posts, has_ext=include_exterior, squad_count=squad_count)
        for v in rr_vals:
            v['hall_id'] = hall.id
        RoleRoutine.create(rr_vals)

    cfg = Config.search([('hall_id', '=', hall.id), ('active', '=', True)], limit=1)
    if not cfg:
        cfg = Config.create({
            'name': f'{hall.name} — Cleaning Roster',
            'hall_id': hall.id,
            'institution_name_bn': DEFAULT_NOTICES['institutionNameBn'],
            'hall_name_bn': f'{hall.name} • মেইনটেন্যান্স সেকশন (DIU)',
            'roster_title_bn': DEFAULT_NOTICES['rosterTitleBn'],
            'office_hours_bn': DEFAULT_NOTICES['officeHoursBn'],
            'roster_start_date': start_date,
            'roster_end_date': end_date,
            'door_card_instruction_bn': DEFAULT_NOTICES['doorCardInstructionBn'],
            'worker_monthly_header_bn': DEFAULT_NOTICES['workerMonthlyHeaderBn'],
            'maintenance_rule_bn': DEFAULT_NOTICES['maintenanceRuleBn'],
            'emergency_backup_rule_bn': DEFAULT_NOTICES['emergencyBackupRuleBn'],
        })

    Staff.recompute_all_substitutes(hall=hall)
    Schedule.generate_all_floor_schedules(cfg)
    SupLine.generate_supervisor_schedule(cfg)
    return cfg


def seed_default_hall_cleaning_records(env, force_reset=False):
    hall = _ensure_rasg2_hall(env)
    Config = env['dsl.hall.cleaning.config']
    Post = env['dsl.hall.cleaning.post']
    Staff = env['dsl.hall.cleaning.staff']
    Routine = env['dsl.hall.cleaning.routine']
    RoleRoutine = env['dsl.hall.cleaning.role.routine']
    Aux = env['dsl.hall.cleaning.auxiliary']
    Schedule = env['dsl.hall.cleaning.schedule']
    SupLine = env['dsl.hall.cleaning.supervisor.line']
    History = env['dsl.hall.cleaning.rotation.history']

    if force_reset:
        Schedule.search([('hall_id', '=', hall.id)]).unlink()
        SupLine.search([('hall_id', '=', hall.id)]).unlink()
        Staff.search([('hall_id', '=', hall.id), ('active', 'in', [True, False])]).unlink()
        Routine.search([('hall_id', '=', hall.id)]).unlink()
        RoleRoutine.search([('hall_id', '=', hall.id)]).unlink()
        Aux.search([('hall_id', '=', hall.id)]).unlink()
        History.search([('hall_id', '=', hall.id)]).unlink()
        Config.search([('hall_id', '=', hall.id), ('active', 'in', [True, False])]).unlink()
        Post.search([('hall_id', '=', hall.id), ('active', 'in', [True, False])]).unlink()

    posts = Post.sync_posts_from_hall(hall, include_exterior=True, reliever_count=3, squad_count=3)
    posts_by_code = {p.code: p for p in posts}

    # Exact RASG-2 Reliever & Squad preferred post mappings
    rel_prefs = {
        'REL_1': ['2', '5', '8', '11', '14', 'G'],
        'REL_2': ['3', '6', '9', '12', '15', 'EXT_FRONT'],
        'REL_3': ['4', '7', '10', '13', '1', 'EXT_BACK'],
    }
    sq_prefs = {
        'SQUAD_1': ['G', '1', '2', '3', '4', '5'],
        'SQUAD_2': ['6', '7', '8', '9', '10', 'EXT_FRONT'],
        'SQUAD_3': ['11', '12', '13', '14', '15', 'EXT_BACK'],
    }
    for code, pref_codes in rel_prefs.items():
        if code in posts_by_code:
            pref_ids = [posts_by_code[c].id for c in pref_codes if c in posts_by_code]
            posts_by_code[code].write({'preferred_post_ids': [(6, 0, pref_ids)]})
    for code, pref_codes in sq_prefs.items():
        if code in posts_by_code:
            pref_ids = [posts_by_code[c].id for c in pref_codes if c in posts_by_code]
            posts_by_code[code].write({'preferred_post_ids': [(6, 0, pref_ids)]})

    if not Staff.search_count([('hall_id', '=', hall.id)]):
        staff_vals = []
        for s in DEFAULT_STAFF:
            post = posts_by_code.get(s['floorKey'])
            staff_vals.append({
                'hall_id': hall.id,
                'post_id': post.id if post else False,
                'sl': s['sl'],
                'name': s['name'],
                'name_bn': s['nameBn'],
                'employee_id_code': s['employeeId'],
                'floor_key': s['floorKey'],
                'assigned_role': s.get('assignedRole', ''),
                'assigned_role_bn': s.get('assignedRoleBn', ''),
                'weekly_off': s['weeklyOff'],
                'duty_category': s.get('dutyCategory', ''),
                'duty_category_bn': s.get('dutyCategoryBn', ''),
                'auxiliary_responsibility_bn': s.get('auxiliaryResponsibilityBn', ''),
            })
        Staff.create(staff_vals)

    if not History.search_count([('hall_id', '=', hall.id)]):
        History.create([{
            'hall_id': hall.id,
            'period_start': ps,
            'period_end': pe,
            'sl': sl,
            'staff_name': nm,
            'employee_id_code': eid,
            'post_id': posts_by_code[fk].id if fk in posts_by_code else False,
            'floor_key': fk,
        } for ps, pe, sl, nm, eid, fk in PREVIOUS_HISTORY_RASG2])

    seed_generic_hall_defaults(
        env, hall,
        start_date=DEFAULT_NOTICES['rosterStartDate'],
        end_date=DEFAULT_NOTICES['rosterEndDate'],
        include_exterior=True,
        reliever_count=3,
        squad_count=3,
    )


def post_init_seed_roster(env):
    seed_default_hall_cleaning_records(env, force_reset=False)
