from django.contrib import admin

from .models import (Enrollment, Guardian, SchoolClass, Section, Student, StudentDocument,
                     StudentGuardian, StudentTransfer)

admin.site.register([SchoolClass, Section, Student, Guardian, StudentGuardian,
                     StudentDocument, Enrollment, StudentTransfer])
