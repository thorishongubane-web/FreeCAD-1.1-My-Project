# SPDX-License-Identifier: LGPL-2.1-or-later
# /**************************************************************************
#                                                                           *
#    Copyright (c) 2024 Ondsel <development@ondsel.com>                     *
#                                                                           *
#    This file is part of FreeCAD.                                          *
#                                                                           *
#    FreeCAD is free software: you can redistribute it and/or modify it     *
#    under the terms of the GNU Lesser General Public License as            *
#    published by the Free Software Foundation, either version 2.1 of the   *
#    License, or (at your option) any later version.                        *
#                                                                           *
#    FreeCAD is distributed in the hope that it will be useful, but         *
#    WITHOUT ANY WARRANTY; without even the implied warranty of             *
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the GNU       *
#    Lesser General Public License for more details.                        *
#                                                                           *
#    You should have received a copy of the GNU Lesser General Public       *
#    License along with FreeCAD. If not, see                                *
#    <https://www.gnu.org/licenses/>.                                       *
#                                                                           *
# **************************************************************************/

import csv
import math
import re
import os
import time
import FreeCAD as App

from pivy import coin
from Part import LineSegment, Compound

from PySide.QtCore import QT_TRANSLATE_NOOP

if App.GuiUp:
    import FreeCADGui as Gui
    from PySide import QtCore, QtGui, QtWidgets
    from PySide.QtWidgets import (
        QPushButton,
        QMenu,
        QDialog,
        QComboBox,
        QLineEdit,
        QGridLayout,
        QLabel,
        QDialogButtonBox,
    )
    from PySide.QtCore import Qt, QPoint
    from PySide.QtGui import QCursor, QIcon, QGuiApplication

import UtilsAssembly
import Preferences

translate = App.Qt.translate

__title__ = "Assembly Command Create Simulation"
__author__ = "Ondsel"
__url__ = "https://www.freecad.org"


class GravityDirectionDialog(QtWidgets.QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Set Gravity Direction")
        # Keep window on top so user can click the 3D View freely
        self.setWindowFlags(self.windowFlags() | QtCore.Qt.WindowStaysOnTopHint)

        layout = QtWidgets.QVBoxLayout(self)

        # 1. Quick Direction Presets
        layout.addWidget(QtWidgets.QLabel("<b>Quick Presets:</b>"))
        preset_layout = QtWidgets.QGridLayout()

        btn_z_neg = QtWidgets.QPushButton("-Z (Down)")
        btn_z_pos = QtWidgets.QPushButton("+Z (Up)")
        btn_y_neg = QtWidgets.QPushButton("-Y")
        btn_y_pos = QtWidgets.QPushButton("+Y")
        btn_x_neg = QtWidgets.QPushButton("-X")
        btn_x_pos = QtWidgets.QPushButton("+X")

        preset_layout.addWidget(btn_z_neg, 0, 0)
        preset_layout.addWidget(btn_z_pos, 0, 1)
        preset_layout.addWidget(btn_y_neg, 1, 0)
        preset_layout.addWidget(btn_y_pos, 1, 1)
        preset_layout.addWidget(btn_x_neg, 2, 0)
        preset_layout.addWidget(btn_x_pos, 2, 1)
        layout.addLayout(preset_layout)

        # Preset Connections
        btn_z_neg.clicked.connect(lambda: self.set_vector(0, 0, -1))
        btn_z_pos.clicked.connect(lambda: self.set_vector(0, 0, 1))
        btn_y_neg.clicked.connect(lambda: self.set_vector(0, -1, 0))
        btn_y_pos.clicked.connect(lambda: self.set_vector(0, 1, 0))
        btn_x_neg.clicked.connect(lambda: self.set_vector(-1, 0, 0))
        btn_x_pos.clicked.connect(lambda: self.set_vector(1, 0, 0))

        layout.addSpacing(10)

        # 2. Interactive Selection Button
        self.btn_pick = QtWidgets.QPushButton("🎯 Pick Face/Edge from 3D View")
        self.btn_pick.setStyleSheet("font-weight: bold; padding: 6px;")
        self.btn_pick.clicked.connect(self.pick_direction_from_3d)
        layout.addWidget(self.btn_pick)

        # Status feedback label for selection
        self.lbl_status = QtWidgets.QLabel("Select a element in 3D view and click Pick.")
        self.lbl_status.setStyleSheet("color: gray; font-size: 10px;")
        layout.addWidget(self.lbl_status)

        layout.addSpacing(10)

        # 3. Manual Inputs & Invert Option
        input_layout = QtWidgets.QHBoxLayout()
        input_layout.addWidget(QtWidgets.QLabel("Vector:"))
        self.input_x = QtWidgets.QLineEdit("0.0")
        self.input_y = QtWidgets.QLineEdit("0.0")
        self.input_z = QtWidgets.QLineEdit("-1.0")

        for f in (self.input_x, self.input_y, self.input_z):
            f.setFixedWidth(45)
            input_layout.addWidget(f)

        btn_invert = QtWidgets.QPushButton("Reverse 🔄")
        btn_invert.clicked.connect(self.invert_vector)
        input_layout.addWidget(btn_invert)
        layout.addLayout(input_layout)

        # OK / Cancel Buttons
        btn_box = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel
        )
        btn_box.accepted.connect(self.accept)
        btn_box.rejected.connect(self.reject)
        layout.addWidget(btn_box)

    def set_vector(self, x, y, z):
        self.input_x.setText(f"{x:.4f}")
        self.input_y.setText(f"{y:.4f}")
        self.input_z.setText(f"{z:.4f}")
        self.lbl_status.setText(f"Vector updated: ({x}, {y}, {z})")

    def invert_vector(self):
        vec = self.get_gravity_vector()
        self.set_vector(-vec.x, -vec.y, -vec.z)

    def pick_direction_from_3d(self):
        selection = Gui.Selection.getSelectionEx()
        if not selection or not selection[0].SubObjects:
            self.lbl_status.setText("⚠️ Click a face or edge in 3D view first!")
            return

        sub_obj = selection[0].SubObjects[0]
        direction = None

        if hasattr(sub_obj, "normalAt"):
            direction = sub_obj.normalAt(0, 0)
        elif hasattr(sub_obj, "tangentAt"):
            direction = sub_obj.tangentAt(0)

        if direction:
            direction.normalize()
            self.set_vector(direction.x, direction.y, direction.z)
            self.lbl_status.setText(f"Selected face/edge normal aligned!")

    def get_gravity_vector(self):
        try:
            vec = App.Vector(
                float(self.input_x.text()),
                float(self.input_y.text()),
                float(self.input_z.text())
            )
            if vec.Length > 0:
                vec.normalize()
            return vec
        except ValueError:
            return App.Vector(0, 0, -1)

class MaterialManualInputDialog(QtWidgets.QDialog):
    """Lets the user type in a material name and density directly,
    for use when FreeCAD's ShapeMaterial / Material properties can't
    be read automatically."""

    # A few common densities as quick-pick buttons (kg/m^3)
    PRESETS = [
        ("Steel", 7850), ("Aluminium", 2700), ("Titanium", 4500),
        ("Brass", 8500), ("Copper", 8960), ("Cast Iron", 7200),
        ("ABS Plastic", 1050), ("PLA Plastic", 1240), ("Nylon", 1150),
    ]

    def __init__(self, parent=None, current_density_kg_m3=7850.0, current_name=""):
        super().__init__(parent)
        self.setWindowTitle("Enter Material Manually")

        layout = QtWidgets.QVBoxLayout(self)

        layout.addWidget(QtWidgets.QLabel(
            "FreeCAD could not read a material/density for this body.<br>"
            "Type one in below, or pick a common material."
        ))

        form = QtWidgets.QFormLayout()
        self.nameEdit = QtWidgets.QLineEdit(current_name)
        self.nameEdit.setPlaceholderText("e.g. Steel")
        form.addRow("Material name:", self.nameEdit)

        self.densityEdit = QtWidgets.QDoubleSpinBox()
        self.densityEdit.setRange(1.0, 30000.0)
        self.densityEdit.setDecimals(2)
        self.densityEdit.setValue(current_density_kg_m3)
        self.densityEdit.setSuffix(" kg/m^3")
        form.addRow("Density:", self.densityEdit)
        layout.addLayout(form)

        preset_grid = QtWidgets.QGridLayout()
        for i, (name, dens) in enumerate(self.PRESETS):
            btn = QtWidgets.QPushButton(f"{name} ({dens})")
            btn.clicked.connect(lambda checked=False, n=name, d=dens: self._apply_preset(n, d))
            preset_grid.addWidget(btn, i // 3, i % 3)
        layout.addLayout(preset_grid)

        btn_box = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel
        )
        btn_box.accepted.connect(self.accept)
        btn_box.rejected.connect(self.reject)
        layout.addWidget(btn_box)

    def _apply_preset(self, name, density_kg_m3):
        self.nameEdit.setText(name)
        self.densityEdit.setValue(density_kg_m3)

    def get_material(self):
        """Returns (name, density_kg_per_mm3) - density already converted
        to the kg/mm^3 unit the rest of this file works in."""
        name = self.nameEdit.text().strip() or "User-Defined Material"
        density_kg_m3 = self.densityEdit.value()
        return name, density_kg_m3 / 1e9


class CommandCreateSimulation:
    def __init__(self):
        pass

    def GetResources(self):
        return {
            "Pixmap": "Assembly_CreateSimulation",
            "MenuText": QT_TRANSLATE_NOOP("Assembly_CreateSimulation", "Simulation"),
            "Accel": "V",
            "ToolTip": QT_TRANSLATE_NOOP(
                "Assembly_CreateSimulation",
                "Creates a new simulation of the current assembly",
            ),
            "CmdType": "ForEdit",
        }

    def IsActive(self):
        if not UtilsAssembly.isAssemblyCommandActive():
            return False

        assembly = UtilsAssembly.activeAssembly()
        joint_types = ["Revolute", "Slider", "Cylindrical"]
        joints = UtilsAssembly.getJointsOfType(assembly, joint_types)
        return len(joints) > 0

    def Activated(self):

        assembly = UtilsAssembly.activeAssembly()
        if not assembly:
            return

        reply = QtWidgets.QMessageBox.question(
            None,
            "Assembly Assistant",
            "🤖 Assembly Assistant\n\n"
            "I will help you prepare this assembly for simulation.\n\n"
            "The first step is to identify the driving axis.\n\n"
            "Continue?",
            QtWidgets.QMessageBox.Yes | QtWidgets.QMessageBox.Cancel,
            QtWidgets.QMessageBox.Yes,
        )

        if reply != QtWidgets.QMessageBox.Yes:
            return

        self.panel = TaskAssemblyCreateSimulation()

        dialog = Gui.Control.showDialog(self.panel)

        if dialog is not None:
            dialog.setAutoCloseOnDeletedDocument(True)
            dialog.setDocumentName(App.ActiveDocument.Name)

        # Default gravity; the direction is set in Setup 1 of 3.
        self.gravity_vector = App.Vector(0, 0, -1)
        self.panel.gravity_vector = self.gravity_vector
        TaskAssemblyCreateSimulation.gravity_vector = self.gravity_vector
        App.Console.PrintMessage(f"Default Gravity Direction: {self.gravity_vector}\n")


######### Simulation Object ###########
class Simulation:
    def __init__(self, feaPy):
        feaPy.Proxy = self
        feaPy.addExtension("App::GroupExtensionPython")

        if not hasattr(feaPy, "aTimeStart"):
            feaPy.addProperty(
                "App::PropertyTime",
                "aTimeStart",
                "Simulation",
                QT_TRANSLATE_NOOP(
                    "App::Property",
                    "Simulation start time.",
                ),
                locked=True,
            )

        if not hasattr(feaPy, "bTimeEnd"):
            feaPy.addProperty(
                "App::PropertyTime",
                "bTimeEnd",
                "Simulation",
                QT_TRANSLATE_NOOP(
                    "App::Property",
                    "Simulation end time.",
                ),
                locked=True,
            )

        if not hasattr(feaPy, "cTimeStepOutput"):
            feaPy.addProperty(
                "App::PropertyTime",
                "cTimeStepOutput",
                "Simulation",
                QT_TRANSLATE_NOOP(
                    "App::Property",
                    "Simulation time step for output.",
                ),
                locked=True,
            )

        if not hasattr(feaPy, "fGlobalErrorTolerance"):
            feaPy.addProperty(
                "App::PropertyFloat",
                "fGlobalErrorTolerance",
                "Simulation",
                QT_TRANSLATE_NOOP(
                    "App::Property",
                    "Integration global error tolerance.",
                ),
                locked=True,
            )

        if not hasattr(feaPy, "jFramesPerSecond"):
            feaPy.addProperty(
                "App::PropertyInteger",
                "jFramesPerSecond",
                "Simulation",
                QT_TRANSLATE_NOOP(
                    "App::Property",
                    "Frames Per Second.",
                ),
                locked=True,
            )

        feaPy.aTimeStart = 0.0
        feaPy.bTimeEnd = 1.0
        feaPy.cTimeStepOutput = 1.0e-2
        feaPy.fGlobalErrorTolerance = 1.0e-6
        feaPy.jFramesPerSecond = 30

        self.motionsChangedCallback = None

    def dumps(self):
        return None

    def loads(self, state):
        return None

    def onChanged(self, feaPy, prop):
        if prop == "Group" and hasattr(self, "motionsChangedCallback"):
            if self.motionsChangedCallback is not None:
                self.motionsChangedCallback()

    def setMotionsChangedCallback(self, callback):
        self.motionsChangedCallback = callback

    def execute(self, feaPy):
        """Do something when doing a recomputation, this method is mandatory"""
        pass

    def getAssembly(self, feaPy):
        assert feaPy.isDerivedFrom("App::FeaturePython"), "Type error"
        for obj in feaPy.InList:
            if obj.isDerivedFrom("Assembly::AssemblyObject"):
                return obj
        return None


class ViewProviderSimulation:
    def __init__(self, vpDoc):
        vpDoc.Proxy = self
        self.Object = vpDoc.Object
        self.setProperties(vpDoc)

    def setProperties(self, vpDoc):
        if not hasattr(vpDoc, "Decimals"):
            vpDoc.addProperty(
                "App::PropertyInteger",
                "Decimals",
                "Space",
                QT_TRANSLATE_NOOP(
                    "App::Property", "The number of decimals to use for calculated texts"
                ),
                locked=True,
            )
            vpDoc.Decimals = 9

    def attach(self, vpDoc):
        """Setup the scene sub-graph of the view provider, this method is mandatory"""
        self.app_obj = vpDoc.Object

        self.display_mode = coin.SoType.fromName("SoFCSelection").createInstance()

        vpDoc.addDisplayMode(self.display_mode, "Wireframe")

    def updateData(self, feaPy, prop):
        """If a property of the handled feature has changed we have the chance to handle this here"""
        pass

    def getDisplayModes(self, vpDoc):
        """Return a list of display modes."""
        return ["Wireframe"]

    def getDefaultDisplayMode(self):
        """Return the name of the default display mode. It must be defined in getDisplayModes."""
        return "Wireframe"

    def onChanged(self, vpDoc, prop):
        """Here we can do something when a single property got changed"""
        pass

    def getIcon(self):
        return ":/icons/Assembly_CreateSimulation.svg"

    def dumps(self):
        """When saving the document this object gets stored using Python's json module.\
                Since we have some un-serializable parts here -- the Coin stuff -- we must define this method\
                to return a tuple of all serializable objects or None."""
        return None

    def loads(self, state):
        """When restoring the serialized object from document we have the chance to set some internals here.\
                Since no data were serialized nothing needs to be done here."""
        return None

    def claimChildren(self):
        return self.app_obj.Group

    def doubleClicked(self, vpDoc):
        task = Gui.Control.activeTaskDialog()
        if task:
            task.reject()

        assembly = vpDoc.Object.Proxy.getAssembly(vpDoc.Object)

        if assembly is None:
            return False

        if UtilsAssembly.activeAssembly() != assembly:
            Gui.ActiveDocument.setEdit(assembly)

        panel = TaskAssemblyCreateSimulation(vpDoc.Object)
        dialog = Gui.Control.showDialog(panel)
        if dialog is not None:
            dialog.setAutoCloseOnDeletedDocument(True)
            dialog.setDocumentName(App.ActiveDocument.Name)

        return True

    def onDelete(self, vobj, subelements):
        for obj in self.claimChildren():
            obj.Document.removeObject(obj.Name)
        return True


########### Motion Object #############
MotionTypes = [
    "Angular",
    "Linear",
]


class Motion:
    def __init__(self, feaPy, motionType=MotionTypes[0], joint=None, formula=""):
        feaPy.Proxy = self

        self.createProperties(feaPy)

        feaPy.MotionType = MotionTypes  # sets the list
        feaPy.MotionType = motionType  # set the initial value
        feaPy.Joint = joint
        feaPy.Formula = formula

    def onDocumentRestored(self, feaPy):
        self.createProperties(feaPy)

    def createProperties(self, feaPy):
        if not hasattr(feaPy, "Joint"):
            feaPy.addProperty(
                "App::PropertyXLinkSubHidden",
                "Joint",
                "Motion",
                QT_TRANSLATE_NOOP("App::Property", "The joint that is moved by the motion"),
                locked=True,
            )

        if not hasattr(feaPy, "Formula"):
            feaPy.addProperty(
                "App::PropertyString",
                "Formula",
                "Motion",
                QT_TRANSLATE_NOOP(
                    "App::Property",
                    "This is the formula of the motion. For example '1.0*time'.",
                ),
                locked=True,
            )

        if not hasattr(feaPy, "MotionType"):
            feaPy.addProperty(
                "App::PropertyEnumeration",
                "MotionType",
                "Motion",
                QT_TRANSLATE_NOOP("App::Property", "The type of the motion"),
                locked=True,
            )

    def dumps(self):
        return None

    def loads(self, state):
        return None

    def onChanged(self, feaPy, prop):
        pass

    def execute(self, feaPy):
        """Do something when doing a recomputation, this method is mandatory"""
        pass

    def getSimulation(self, feaPy):
        for obj in feaPy.InList:
            if hasattr(obj, "Proxy"):
                if hasattr(obj.Proxy, "setMotionsChangedCallback"):
                    return obj
        return None

    def getAssembly(self, feaPy):
        simulation = self.getSimulation(feaPy)
        if simulation is not None:
            return simulation.Proxy.getAssembly(simulation)
        return None


class ViewProviderMotion:
    def __init__(self, vp):
        vp.Proxy = self
        self.updateLabel()

    def attach(self, vpDoc):
        """Setup the scene sub-graph of the view provider, this method is mandatory"""
        self.app_obj = vpDoc.Object

        self.display_mode = coin.SoType.fromName("SoFCSelection").createInstance()

        vpDoc.addDisplayMode(self.display_mode, "Wireframe")

    def updateData(self, feaPy, prop):
        """If a property of the handled feature has changed we have the chance to handle this here"""
        pass

    def getDisplayModes(self, vpDoc):
        """Return a list of display modes."""
        return ["Wireframe"]

    def getDefaultDisplayMode(self):
        """Return the name of the default display mode. It must be defined in getDisplayModes."""
        return "Wireframe"

    def onChanged(self, vpDoc, prop):
        """Here we can do something when a single property got changed"""
        # App.Console.PrintMessage("Change property: " + str(prop) + "\n")
        pass

    def getIcon(self):
        if self.app_obj.MotionType == "Angular":
            return ":/icons/button_rotate.svg"

        return ":/icons/button_right.svg"

    def dumps(self):
        """When saving the document this object gets stored using Python's json module.\
                Since we have some un-serializable parts here -- the Coin stuff -- we must define this method\
                to return a tuple of all serializable objects or None."""
        return None

    def loads(self, state):
        """When restoring the serialized object from document we have the chance to set some internals here.\
                Since no data were serialized nothing needs to be done here."""
        return None

    def doubleClicked(self, vpDoc):
        self.openEditDialog()

    def openEditDialog(self):
        assembly = self.getAssembly()

        if assembly is None:
            return False

        joint = None
        if self.app_obj.Joint is not None:
            joint = self.app_obj.Joint[0]

        dialog = MotionEditDialog(assembly, self.app_obj.MotionType, joint, self.app_obj.Formula)
        if dialog.exec_():
            self.app_obj.MotionType = dialog.motionType
            self.app_obj.Joint = dialog.joint
            self.app_obj.Formula = dialog.formula

            self.updateLabel()

    def updateLabel(self):
        if self.app_obj.Joint is None:
            return

        typeStr = "Linear" if self.app_obj.MotionType == "Linear" else "Angular"

        self.app_obj.Label = "{label} ({type_})".format(
            label=self.app_obj.Joint[0].Label, type_=translate("Assembly", typeStr)
        )

    def getAssembly(self):
        assembly = self.app_obj.Proxy.getAssembly(self.app_obj)

        if assembly is None:
            return None

        if UtilsAssembly.activeAssembly() != assembly:
            Gui.ActiveDocument.setEdit(assembly)

        return assembly


class MotionEditDialog:
    def __init__(self, assembly, motionType=MotionTypes[0], joint=None, formula="5*time"):
        self.assembly = assembly
        self.motionType = motionType
        self.joint = joint
        self.formula = formula

        # Create a non-modal, frameless dialog
        self.dialog = QDialog()
        self.dialog.setWindowFlags(Qt.Popup)
        self.initialPos = QCursor.pos()
        self.dialog.setMinimumSize(500, 200)  # Set a reasonable minimum size

        # Create the joints combobox
        self.joint_combo = QComboBox(self.dialog)
        self.setup_joint_combo()

        # Create the motion type combobox
        self.motion_type_combo = QComboBox(self.dialog)
        self.setup_motiontype_combo()

        def on_motion_type_changed(text):
            self.motionType = text

        self.motion_type_combo.currentTextChanged.connect(on_motion_type_changed)

        def on_joint_changed(index):
            self.joint = self.joint_combo.itemData(index)
            self.setup_motiontype_combo()  # Refresh the motion combo box based on the new joint type

        self.joint_combo.currentIndexChanged.connect(on_joint_changed)

        # Create the line edit for the formula
        formula_edit = QLineEdit(self.dialog)
        formula_edit.setText(self.formula)
        formula_edit.setPlaceholderText(translate("Assembly", "Enter your formula..."))

        # Connect the line edit to update the Formula property
        def on_formula_changed(text):
            self.formula = text

        formula_edit.textChanged.connect(on_formula_changed)

        self.setupHelpSection()

        # Create Ok and Cancel buttons
        button_box = QDialogButtonBox(
            QDialogButtonBox.Ok | QDialogButtonBox.Cancel, Qt.Horizontal, self.dialog
        )
        button_box.accepted.connect(self.dialog.accept)
        button_box.rejected.connect(self.dialog.reject)

        # Set up the layout of the dialog
        layout = QGridLayout(self.dialog)

        # Add labels and widgets to the layout
        layout.addWidget(QLabel("Joint"), 0, 0)
        layout.addWidget(self.joint_combo, 0, 1)

        layout.addWidget(QLabel("Motion Type"), 1, 0)
        layout.addWidget(self.motion_type_combo, 1, 1)

        layout.addWidget(QLabel("Formula"), 2, 0)
        layout.addWidget(formula_edit, 2, 1)

        # Add the help label above the buttons
        layout.addWidget(self.help_label0, 3, 0, 1, 2)
        layout.addWidget(self.help_label1, 4, 0, 1, 2)
        layout.addWidget(self.help_label2, 5, 0, 1, 2)
        layout.addWidget(self.help_label3, 6, 0, 1, 2)
        layout.addWidget(self.help_label4, 7, 0, 1, 2)
        layout.addWidget(self.help_label5, 8, 0, 1, 2)
        layout.addWidget(self.help_label6, 9, 0, 1, 2)
        layout.addWidget(self.help_label7, 10, 0, 1, 2)
        # Add the help button and button box in the next row
        layout.addWidget(self.help_button, 11, 0)

        layout.addWidget(button_box, 11, 1)

        self.positionDialog()

    def setupHelpSection(self):

        # Create the help QLabels and set them to be initially hidden
        self.help_label0 = QLabel(
            translate(
                "Assembly",
                "In capital are variables that you need to replace with actual values. More details about each example in its tooltip.",
            ),
            self.dialog,
        )
        self.help_label1 = QLabel(translate("Assembly", " - Linear: C + VEL*time"), self.dialog)
        self.help_label2 = QLabel(
            translate("Assembly", " - Quadratic: C + VEL*time + ACC*time^2"), self.dialog
        )
        self.help_label3 = QLabel(
            translate("Assembly", " - Harmonic: C + AMP*sin(VEL*time - PHASE)"), self.dialog
        )
        self.help_label4 = QLabel(
            translate("Assembly", " - Exponential: C*exp(time/TIMEC)"), self.dialog
        )
        self.help_label5 = QLabel(
            translate(
                "Assembly",
                " - Smooth Step: L1 + (L2 - L1)*((1/2) + (1/pi)*arctan(SLOPE*(time - T0)))",
            ),
            self.dialog,
        )
        self.help_label6 = QLabel(
            translate(
                "Assembly",
                " - Smooth Square Impulse: (H/pi)*(arctan(SLOPE*(time - T1)) - arctan(SLOPE*(time - T2)))",
            ),
            self.dialog,
        )
        self.help_label7 = QLabel(
            translate(
                "Assembly",
                " - Smooth Ramp Top Impulse: ((1/pi)*(arctan(1000*(time - T1)) - arctan(1000*(time - T2))))*(((H2 - H1)/(T2 - T1))*(time - T1) + H1)",
            ),
            self.dialog,
        )

        self.help_label1.setToolTip(
            translate(
                "Assembly",
                """C is a constant offset.
VEL is a velocity or slope or gradient of the straight line.""",
            )
        )
        self.help_label2.setToolTip(
            translate(
                "Assembly",
                """C is a constant offset.
VEL is the velocity or slope or gradient of the straight line.
ACC is the acceleration or coefficient of the second order. The function is a parabola.""",
            )
        )
        self.help_label3.setToolTip(
            translate(
                "Assembly",
                """C is a constant offset.
AMP is the amplitude of the sine wave.
VEL is the angular velocity in radians per second.
PHASE is the phase of the sine wave.""",
            )
        )
        self.help_label4.setToolTip(
            translate(
                "Assembly",
                """C is a constant.
TIMEC is the time constant of the exponential function.""",
            )
        )
        self.help_label5.setToolTip(
            translate(
                "Assembly",
                """L1 is step level before time = T0.
L2 is step level after time = T0.
SLOPE defines the steepness of the transition between L1 and L2 about time = T0. Higher values gives sharper cornered steps. SLOPE = 1000 or greater are suitable.""",
            )
        )
        self.help_label6.setToolTip(
            translate(
                "Assembly",
                """H is the height of the impulse.
T1 is the start of the impulse.
T2 is the end of the impulse.
SLOPE defines the steepness of the transition between 0 and H about time = T1 and T2. Higher values gives sharper cornered impulses. SLOPE = 1000 or greater are suitable.""",
            )
        )
        self.help_label7.setToolTip(
            translate(
                "Assembly",
                """This is similar to the square impulse but the top has a sloping ramp. It is good for building a smooth piecewise linear function by adding a series of these.
T1 is the start of the impulse.
T2 is the end of the impulse.
H1 is the height at T1 at the beginning of the ramp.
H2 is the height at T2 at the end of the ramp.
SLOPE defines the steepness of the transition between 0 and H1 and H2 to 0 about time = T1 and T2 respectively. Higher values gives sharper cornered impulses. SLOPE = 1000 or greater are suitable.""",
            )
        )

        self.help_label0.setWordWrap(True)
        self.help_label1.setWordWrap(True)
        self.help_label2.setWordWrap(True)
        self.help_label3.setWordWrap(True)
        self.help_label4.setWordWrap(True)
        self.help_label5.setWordWrap(True)
        self.help_label6.setWordWrap(True)
        self.help_label7.setWordWrap(True)

        width = 1000
        self.help_label0.setFixedWidth(width)
        self.help_label1.setFixedWidth(width)
        self.help_label2.setFixedWidth(width)
        self.help_label3.setFixedWidth(width)
        self.help_label4.setFixedWidth(width)
        self.help_label5.setFixedWidth(width)
        self.help_label6.setFixedWidth(width)
        self.help_label7.setFixedWidth(width)

        self.help_label0.setVisible(False)
        self.help_label1.setVisible(False)
        self.help_label2.setVisible(False)
        self.help_label3.setVisible(False)
        self.help_label4.setVisible(False)
        self.help_label5.setVisible(False)
        self.help_label6.setVisible(False)
        self.help_label7.setVisible(False)

        self.help_label1.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.help_label2.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.help_label3.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.help_label4.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.help_label5.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.help_label6.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.help_label7.setTextInteractionFlags(Qt.TextSelectableByMouse)
        # Create the Help button
        self.help_button = QPushButton(translate("Assembly", "Help"), self.dialog)

        # Slot to toggle help visibility and button text
        def toggle_help():
            show = not self.help_label1.isVisible()
            self.help_label0.setVisible(show)
            self.help_label1.setVisible(show)
            self.help_label2.setVisible(show)
            self.help_label3.setVisible(show)
            self.help_label4.setVisible(show)
            self.help_label5.setVisible(show)
            self.help_label6.setVisible(show)
            self.help_label7.setVisible(show)

            if show:
                self.help_button.setText(translate("Assembly", "Hide help"))
            else:
                self.help_button.setText(translate("Assembly", "Help"))

            self.positionDialog()

        self.help_button.clicked.connect(toggle_help)

    def positionDialog(self):
        self.dialog.adjustSize()

        # Get the screen where the mouse is located
        screen = QGuiApplication.screenAt(self.initialPos)
        screen_geometry = (
            screen.availableGeometry()
            if screen
            else QApplication.primaryScreen().availableGeometry()
        )

        # Calculate the position of the dialog to ensure it stays within the screen
        dialog_position = self.initialPos

        # Adjust position to keep the dialog within the screen bounds
        if dialog_position.x() + self.dialog.width() > screen_geometry.right():
            dialog_position.setX(screen_geometry.right() - self.dialog.width())
        if dialog_position.y() + self.dialog.height() > screen_geometry.bottom():
            dialog_position.setY(screen_geometry.bottom() - self.dialog.height())

        # Ensure the dialog does not go above or to the left of the screen
        if dialog_position.x() < screen_geometry.left():
            dialog_position.setX(screen_geometry.left())
        if dialog_position.y() < screen_geometry.top():
            dialog_position.setY(screen_geometry.top())

        # Move the dialog to the final position
        self.dialog.move(dialog_position)

    def setup_joint_combo(self):
        # Function to set up the joint combo box based on the selected motion type

        self.joint_combo.clear()  # Clear existing items

        jointTypes = ["Revolute", "Slider", "Cylindrical"]

        joints = UtilsAssembly.getJointsOfType(self.assembly, jointTypes)

        # Add joints to the combo box with labels and icons
        for joint in joints:
            joint_label = joint.Label
            joint_icon = QIcon(joint.ViewObject.Icon)
            self.joint_combo.addItem(joint_icon, joint_label, userData=joint)

        # Set the current value based on the object's Joint property
        if self.joint in joints:
            self.joint_combo.setCurrentText(self.joint.Label)
        elif len(joints) > 0:
            self.joint = joints[0]

    def setup_motiontype_combo(self):
        self.motion_type_combo.clear()  # Clear existing items

        if self.joint is None:
            return

        if self.joint.JointType == "Revolute":
            types = ["Angular"]
        elif self.joint.JointType == "Slider":
            types = ["Linear"]
        else:
            types = ["Angular", "Linear"]

        self.motion_type_combo.addItems(types)

        # Set current value based on the object's MotionType
        if self.motionType in types:
            self.motion_type_combo.setCurrentText(self.motionType)
        else:
            # self.motionType is no longer available, so we reset it to first entry
            self.motionType = types[0]

    def exec_(self):
        return self.dialog.exec()


######### Create Simulation Task ###########
class PendulumDynamics:
    """Rigid body rotating about ONE fixed axis under gravity (SI units).

    Equation of motion about the pivot axis a (unit vector):
        Ip * theta'' = tau(theta) - c * theta'
    with
        Ip       = a.(J_com a) + m * d^2          (parallel-axis theorem)
        d        = |component of (com - pivot) perpendicular to a|
        tau(th)  = m * g * a . ( r_perp(th) x g_hat )   (gravity torque, right-hand rule)
        r_perp(th) = r0 cos(th) + (a x r0) sin(th)      (Rodrigues rotation about a)
    theta is the rotation from the start pose, positive by the right-hand rule
    about a. Integrated with classical 4th-order Runge-Kutta.
    """

    @staticmethod
    def _dot(u, v):
        return u[0] * v[0] + u[1] * v[1] + u[2] * v[2]

    @staticmethod
    def _cross(u, v):
        return (u[1] * v[2] - u[2] * v[1],
                u[2] * v[0] - u[0] * v[2],
                u[0] * v[1] - u[1] * v[0])

    def __init__(self, mass, I_axis_com, axis, pivot_m, com_m, g_hat, g=9.81, damping=0.0):
        d = self._dot
        n = math.sqrt(d(axis, axis))
        self.a = (axis[0] / n, axis[1] / n, axis[2] / n)
        gn = math.sqrt(d(g_hat, g_hat))
        self.gh = (g_hat[0] / gn, g_hat[1] / gn, g_hat[2] / gn)
        self.m = float(mass)
        self.g = float(g)
        self.c = float(damping)
        r = (com_m[0] - pivot_m[0], com_m[1] - pivot_m[1], com_m[2] - pivot_m[2])
        rpar = d(r, self.a)
        self.r0 = (r[0] - self.a[0] * rpar, r[1] - self.a[1] * rpar, r[2] - self.a[2] * rpar)
        self.arm = math.sqrt(d(self.r0, self.r0))                 # d  [m]
        self.Ip = float(I_axis_com) + self.m * self.arm ** 2        # inertia about pivot axis
        self.a_x_r0 = self._cross(self.a, self.r0)
        # tau(th) = A cos(th) + B sin(th)
        self.A = self.m * self.g * d(self.a, self._cross(self.r0, self.gh))
        self.B = self.m * self.g * d(self.a, self._cross(self.a_x_r0, self.gh))
        self.theta = 0.0
        self.omega = 0.0
        self.time = 0.0
        self.diss = 0.0          # energy removed by the damper so far [J]

    # helpers
    def torque(self, th):
        return self.A * math.cos(th) + self.B * math.sin(th)

    def potential(self, th):
        rp = (self.r0[0] * math.cos(th) + self.a_x_r0[0] * math.sin(th),
              self.r0[1] * math.cos(th) + self.a_x_r0[1] * math.sin(th),
              self.r0[2] * math.cos(th) + self.a_x_r0[2] * math.sin(th))
        return -self.m * self.g * self._dot(self.gh, rp)

    def energy(self):
        return 0.5 * self.Ip * self.omega ** 2 + self.potential(self.theta)

    def stable_equilibrium(self):
        """theta (rad, relative to the start pose) of the stable hanging position."""
        return math.atan2(self.B, self.A) + math.pi / 2.0

    def small_angle_period(self):
        """Period (s) of small oscillations about the stable equilibrium, or None."""
        R = math.hypot(self.A, self.B)
        if R < 1e-12 or self.Ip <= 0:
            return None
        return 2.0 * math.pi / math.sqrt(R / self.Ip)

    def _acc(self, th, w):
        return (self.torque(th) - self.c * w) / self.Ip

    #  integration
    def step(self, h):
        th, w = self.theta, self.omega
        k1t, k1w = w, self._acc(th, w)
        k2t, k2w = w + 0.5 * h * k1w, self._acc(th + 0.5 * h * k1t, w + 0.5 * h * k1w)
        k3t, k3w = w + 0.5 * h * k2w, self._acc(th + 0.5 * h * k2t, w + 0.5 * h * k2w)
        k4t, k4w = w + h * k3w, self._acc(th + h * k3t, w + h * k3w)
        self.theta = th + h / 6.0 * (k1t + 2 * k2t + 2 * k3t + k4t)
        self.omega = w + h / 6.0 * (k1w + 2 * k2w + 2 * k3w + k4w)
        self.diss += 0.5 * h * self.c * (w * w + self.omega * self.omega)
        self.time += h

    def advance(self, dt, max_h=0.001, rec_dt=None, on_sample=None):
        """Advance dt seconds. With rec_dt and on_sample, the steps land exactly on
        multiples of rec_dt and on_sample(self) is called there (for recording)."""
        if not rec_dt or on_sample is None:
            n = max(1, int(math.ceil(dt / max_h)))
            h = dt / n
            for _ in range(n):
                self.step(h)
            return
        k = getattr(self, "_rec_k", 0)
        t_end = self.time + dt
        while self.time < t_end - 1e-12:
            nxt = (k + 1) * rec_dt
            h = min(max_h, t_end - self.time, nxt - self.time)
            if h <= 1e-12:
                h = min(max_h, t_end - self.time)
            self.step(h)
            if abs(self.time - nxt) < 1e-9:
                self.time = nxt
                k += 1
                on_sample(self)
        self._rec_k = k


class TaskAssemblyCreateSimulation(QtCore.QObject):
    def __init__(self, simFeaturePy=None):
        self.currentStep = 0
        super().__init__()
        self.assembly = UtilsAssembly.activeAssembly()

        self.initialPlcs = UtilsAssembly.saveAssemblyPartsPlacements(self.assembly)

        self.doc = self.assembly.Document
        self.gui_doc = Gui.getDocument(self.doc)

        self.view = self.gui_doc.activeView()

        if not self.assembly or not self.view or not self.doc:
            return

        self.runKinematicsTimer = QtCore.QTimer()
        self.runKinematicsTimer.setSingleShot(True)
        self.runKinematicsTimer.timeout.connect(self.displayLastFrame)

        self.animationTimer = QtCore.QTimer()
        self.animationTimer.setInterval(50)  # ms
        self.animationTimer.timeout.connect(self.playAnimation)

        self.form = Gui.PySideUic.loadUi(":/panels/TaskAssemblyCreateSimulation.ui")

        layout = self.form.verticalLayout_2

        # Simulation Assistant

        assistantGroup = QtWidgets.QGroupBox("🤖 Simulation Assistant")

        self.assistantLayout = QtWidgets.QVBoxLayout()

        self.assistantTitle = QtWidgets.QLabel(
            "<h2>🤖 Simulation Assistant</h2>"
        )

        self.assistantLayout.addWidget(self.assistantTitle)

        self.assistantStatus = QtWidgets.QLabel(
            "<b>Step 1 of 6</b><br><br>"
            "Let's identify the driving axis.<br><br>"
            "Press <b>Highlight Axis</b> to begin."
        )

        self.assistantStatus.setWordWrap(True)

        self.assistantLayout.addWidget(self.assistantStatus)

        self.assistantButtonYes = QtWidgets.QPushButton("✓ Yes")
        self.assistantButtonNo = QtWidgets.QPushButton("↻ Recalculate")

        self.assistantButtonYes.hide()
        self.assistantButtonNo.hide()

        self.assistantLayout.addWidget(self.assistantButtonYes)
        self.assistantLayout.addWidget(self.assistantButtonNo)

        self.highlightAxisButton = QtWidgets.QPushButton("Highlight Axis")
        self.RecheckButton = QtWidgets.QPushButton("Recheck assembly")

        self.infoButton = QtWidgets.QPushButton("ℹ️ Detailed Assembly Info")

        self.exportCsvButton = QtWidgets.QPushButton("📊 Export Calculations (Excel / CSV)")
        self.exportCsvButton.clicked.connect(self.export_simulation_calculations_to_csv)

        self.axisYesButton = QtWidgets.QPushButton("✓ Yes")

        self.axisChooseButton = QtWidgets.QPushButton("Choose Another")

        self.highlightAxisButton.clicked.connect(
            self.onAssistantButton
        )

        self.RecheckButton.clicked.connect(
            self.RecheckAssembly
        )

        self.infoButton.clicked.connect(
            self.show_assembly_info
        )

        self.backButton = QtWidgets.QPushButton("⬅ Back")
        self.backButton.clicked.connect(self.goBackStep)
        self.backButton.setEnabled(False)

        self.assistantLayout.addWidget(self.highlightAxisButton)
        self.assistantLayout.addWidget(self.RecheckButton)
        self.assistantLayout.addWidget(self.backButton)
        self.assistantLayout.addWidget(self.infoButton)

        self.assistantLayout.addWidget(self.exportCsvButton)
        self.exportCsvButton.hide()  # shown only after all parameters are collected (Step 6)

        # Swing simulation widgets (shown at the final step)
        self.swingWidget = QtWidgets.QWidget()
        _sl = QtWidgets.QVBoxLayout(self.swingWidget)
        _sl.setContentsMargins(0, 0, 0, 0)
        self.swingStatus = QtWidgets.QLabel("Swing simulation: start from the tilted pose.")
        self.swingStatus.setWordWrap(True)
        _row = QtWidgets.QHBoxLayout()
        _row.addWidget(QtWidgets.QLabel("Damping (N·m·s/rad):"))
        self.swingDampSpin = QtWidgets.QDoubleSpinBox()
        self.swingDampSpin.setDecimals(4)
        self.swingDampSpin.setRange(0.0, 1000.0)
        self.swingDampSpin.setSingleStep(0.001)
        self.swingDampSpin.setValue(0.0)
        _row.addWidget(self.swingDampSpin)
        _row.addWidget(QtWidgets.QLabel("Speed ×"))
        self.swingSpeedSpin = QtWidgets.QDoubleSpinBox()
        self.swingSpeedSpin.setRange(0.1, 10.0)
        self.swingSpeedSpin.setSingleStep(0.1)
        self.swingSpeedSpin.setValue(1.0)
        _row.addWidget(self.swingSpeedSpin)
        self.swingButton = QtWidgets.QPushButton("▶ Simulate Swing in FreeCAD")
        self.swingButton.clicked.connect(self.toggleSwing)
        self.matlabCheckButton = QtWidgets.QPushButton("📈 Save MATLAB Check Script (.m)")
        self.matlabCheckButton.clicked.connect(self.saveMatlabCheckScript)
        _row2 = QtWidgets.QHBoxLayout()
        _row2.addWidget(QtWidgets.QLabel("Initial velocity (rad/s):"))
        self.swingOmegaSpin = QtWidgets.QDoubleSpinBox()
        self.swingOmegaSpin.setDecimals(3)
        self.swingOmegaSpin.setRange(-200.0, 200.0)
        self.swingOmegaSpin.setSingleStep(0.1)
        self.swingOmegaSpin.setValue(0.0)
        self.swingOmegaSpin.setToolTip(
            "Angular velocity about the joint axis at the start (right-hand rule). "
            "Used by the FreeCAD swing, the MATLAB check script and the DAP3D export.")
        _row2.addWidget(self.swingOmegaSpin)
        _row3 = QtWidgets.QHBoxLayout()
        _row3.addWidget(QtWidgets.QLabel("Run time (s, 0 = until stopped):"))
        self.swingTimeSpin = QtWidgets.QDoubleSpinBox()
        self.swingTimeSpin.setDecimals(2)
        self.swingTimeSpin.setRange(0.0, 600.0)
        self.swingTimeSpin.setSingleStep(0.5)
        self.swingTimeSpin.setValue(3.0)
        self.swingTimeSpin.setToolTip("The swing stops by itself after this time and the trajectory is saved.")
        _row3.addWidget(self.swingTimeSpin)
        _row3.addWidget(QtWidgets.QLabel("Record step (s):"))
        self.swingRecSpin = QtWidgets.QDoubleSpinBox()
        self.swingRecSpin.setDecimals(4)
        self.swingRecSpin.setRange(0.001, 1.0)
        self.swingRecSpin.setSingleStep(0.001)
        self.swingRecSpin.setValue(0.005)
        self.swingRecSpin.setToolTip("Use the same value as the DAP3D reporting step so the rows line up.")
        _row3.addWidget(self.swingRecSpin)
        self.swingSaveButton = QtWidgets.QPushButton("💾 Save Swing Trajectory (.xlsx)")
        self.swingSaveButton.clicked.connect(lambda: self._saveSwingTrajectory(prompt=True))
        self.swingSaveButton.setEnabled(False)
        _sl.addWidget(self.swingStatus)
        _sl.addLayout(_row)
        _sl.addLayout(_row2)
        _sl.addLayout(_row3)
        _sl.addWidget(self.swingButton)
        _sl.addWidget(self.matlabCheckButton)
        _sl.addWidget(self.swingSaveButton)
        self.assistantLayout.addWidget(self.swingWidget)
        self.swingWidget.hide()
        self._swingRunning = False

        # Setup widgets (gravity / tilt / material), used before the axis step
        self.setupStage = 0
        self.setupActionButton = QtWidgets.QPushButton("")
        self.setupConfirmButton = QtWidgets.QPushButton("✓ Confirm")
        self.setupBodyCombo = QtWidgets.QComboBox()
        self.tiltWidget = QtWidgets.QWidget()
        _tl = QtWidgets.QHBoxLayout(self.tiltWidget)
        _tl.setContentsMargins(0, 0, 0, 0)
        self.tiltSlider = QtWidgets.QSlider(QtCore.Qt.Orientation.Horizontal)
        self.tiltSlider.setRange(-1800, 1800)  # tenths of a degree
        self.tiltSpin = QtWidgets.QDoubleSpinBox()
        self.tiltSpin.setRange(-180.0, 180.0)
        self.tiltSpin.setDecimals(1)
        self.tiltSpin.setSingleStep(1.0)
        self.tiltSpin.setSuffix(" °")
        self.tiltSpin.setKeyboardTracking(False)  # apply on Enter, not per keystroke
        _tl.addWidget(self.tiltSlider, 1)
        _tl.addWidget(self.tiltSpin)
        self.tiltSlider.valueChanged.connect(self._onTiltSlider)
        self.tiltSpin.valueChanged.connect(self._onTiltSpin)
        self.assistantLayout.insertWidget(2, self.tiltWidget)
        self.assistantLayout.insertWidget(3, self.setupBodyCombo)
        self.assistantLayout.insertWidget(4, self.setupActionButton)
        self.assistantLayout.insertWidget(5, self.setupConfirmButton)
        self._hideSetupWidgets()

        assistantGroup.setLayout(self.assistantLayout)
        layout.insertWidget(0, assistantGroup)

        self.analyseAssembly()

        self.form.motionList.installEventFilter(self)
        self.setSpinboxPrecision(self.form.TimeStartSpinBox, 9)
        self.setSpinboxPrecision(self.form.TimeEndSpinBox, 9)
        self.setSpinboxPrecision(self.form.TimeStepOutputSpinBox, 9)
        self.setSpinboxPrecision(self.form.GlobalErrorToleranceSpinBox, 9, App.Units.Length)
        self.form.motionList.itemDoubleClicked.connect(self.onItemDoubleClicked)
        self.form.TimeStartSpinBox.valueChanged.connect(self.onTimeStartChanged)
        self.form.TimeEndSpinBox.valueChanged.connect(self.onTimeEndChanged)
        self.form.TimeStepOutputSpinBox.valueChanged.connect(self.onTimeStepOutputChanged)
        self.form.GlobalErrorToleranceSpinBox.valueChanged.connect(
            self.onGlobalErrorToleranceChanged
        )
        self.form.RunKinematicsButton.clicked.connect(self.runKinematics)
        self.form.frameSlider.valueChanged.connect(self.onFrameChanged)
        self.form.FramesPerSecondSpinBox.valueChanged.connect(self.onFramesPerSecondChanged)
        self.form.PlayBackwardButton.clicked.connect(self.animationTimerStartBackward)
        self.form.PlayForwardButton.clicked.connect(self.animationTimerStartForward)
        self.form.StepBackwardButton.clicked.connect(self.stepBackward)
        self.form.StepForwardButton.clicked.connect(self.stepForward)
        self.form.StopButton.clicked.connect(self.stopAnimation)
        self.form.AddButton.clicked.connect(self.addMotionClicked)
        self.form.RemoveButton.clicked.connect(self.deleteSelectedMotions)
        self.form.groupBox_player.hide()

        if simFeaturePy:
            self.simFeaturePy = simFeaturePy
            App.setActiveTransaction("Edit " + simFeaturePy.Label + " Simulation")
            self.onMotionsChanged()
        else:
            App.setActiveTransaction("Create Simulation")
            self.createSimulationObject()

        self.setUiInitialValues()

        self.simFeaturePy.Proxy.setMotionsChangedCallback(self.onMotionsChanged)

        self.currentFrm = 1
        self.startFrm = 1
        self.endFrm = 100
        self.fps = 30
        self.deltaTime = 1.0 / self.fps
        self.startTime = time.time()
        self.index = 0

    def analyseAssembly(self):
        self.currentStep = 0
        self.setupStage = 0
        self._axisSetupDone = False
        self._materialManual = {}
        self._chosenMaterial = None
        self._bodyMaterials = {}
        self._hideSetupWidgets()
        self.infoButton.show()

        bodies = []
        revolute = 0
        fixed = 0
        slider = 0

        # Reset detected bodies
        self.groundedBody = None
        self.movingBody = None

        App.Console.PrintMessage("\n Starting Assembly Analysis \n")

        # 1. Collect all components in active assembly
        for obj in self.doc.Objects:
            is_component = (
                obj.isDerivedFrom("PartDesign::Body") or
                obj.isDerivedFrom("App::Part") or
                obj.isDerivedFrom("App::Link")
            )

            if is_component and (
                (hasattr(obj, "getParentGeoFeatureGroup") and obj.getParentGeoFeatureGroup() == self.assembly) or
                (hasattr(self.assembly, "Group") and obj in self.assembly.Group)
            ):
                bodies.append(obj)
                App.Console.PrintMessage(f"Found Component: {obj.Label} ({obj.Name})\n")

        self.assemblyBodies = list(bodies)

        # 2. Extract Grounded Objects and count Joints

        grounded_objects = set()

        for obj in self.doc.Objects:
            is_grounded_joint = (
                "Grounded" in obj.Name or
                "Grounded" in str(getattr(obj, "TypeId", "")) or
                getattr(obj, "JointType", "") in ["Grounded", "Fixed"]
            )

            if is_grounded_joint:
                for prop in ["ObjectToGround", "DataObjectToGround", "Target"]:
                    target = getattr(obj, prop, None)
                    if target:
                        grounded_objects.add(target)

                ref1 = getattr(obj, "Reference1", None)
                if ref1:
                    if isinstance(ref1, (list, tuple)) and len(ref1) > 0:
                        elem = ref1[0]
                        if isinstance(elem, (list, tuple)) and len(elem) > 0:
                            grounded_objects.add(elem[0])
                        else:
                            grounded_objects.add(elem)

            if hasattr(obj, "JointType"):
                if obj.JointType == "Revolute":
                    revolute += 1
                elif obj.JointType == "Fixed":
                    fixed += 1
                elif obj.JointType == "Slider":
                    slider += 1

        # 3. Match Grounded Objects to Assembly Components

        grounded_count = 0

        for body in bodies:
            linked_obj = getattr(body, "LinkedObject", None)

            if body in grounded_objects or (linked_obj and linked_obj in grounded_objects):
                grounded_count += 1
                if self.groundedBody is None:
                    self.groundedBody = body

        for body in bodies:
            if body != self.groundedBody:
                self.movingBody = body
                break

        moving_count = max(0, len(bodies) - grounded_count)

        # Console summary
        App.Console.PrintMessage(f"Total Bodies: {len(bodies)}\n")
        App.Console.PrintMessage(f"Grounded Body: {self.groundedBody.Label if self.groundedBody else 'None'}\n")
        App.Console.PrintMessage(f"Moving Body: {self.movingBody.Label if self.movingBody else 'None'}\n")
        App.Console.PrintMessage(" Analysis Complete \n\n")

        # 4. Update Assistant UI
        self.assistantStep(
            1,
            6,
            "Assembly Analysis",
            f"""
            I analysed your assembly.<br><br>

            <b>Bodies</b><br>
            • Total Bodies : {len(bodies)}<br>
            • Grounded : {grounded_count}<br>
            • Moving : {moving_count}<br><br>

            <b>Joints</b><br>
            • Revolute : {revolute}<br>
            • Fixed : {fixed}<br>
            • Slider : {slider}<br><br>

            Does this look correct?
            """
        )

        self.highlightAxisButton.setText("Confirm Assembly")
        self.highlightAxisButton.show()
        self.RecheckButton.setText("Recheck assembly")
        self.RecheckButton.show()
        self.updateBackButtonState()

    def RecheckAssembly(self):
        # If the assembly analysis is not correct
        # Re-analyse the assembly and reset the assistant

        if self.RecheckButton.text() == "Recheck assembly":

            self.analyseAssembly()
            return

        # Re-analyse the assembly and rehighlight the driving axis

        if self.RecheckButton.text() == "Recheck axis":

            self.highlightDrivingAxis()
            return

    def onAssistantButton(self):

        # Step 0: Assembly analysis confirmed

        if self.highlightAxisButton.text() == "Confirm Assembly":

            self.infoButton.hide()
            self.showGravitySetup()
            return

        # Step 1/2: Driving axis highlighted

        if self.highlightAxisButton.text() == "Confirm Axis":

            self.showInitialBodyState()
            return

    def assistantStep(self, step, total, title, text):

        self.assistantTitle.setText(
            f"<h2>🤖 Simulation Assistant</h2>"
            f"<h3>Step {step} of {total}</h3>"
        )

        self.assistantStatus.setText(
            f"<b>{title}</b><br><br>{text}"
        )

        if hasattr(self, 'exportCsvButton'):
            self.exportCsvButton.hide()
        self._hideSwingWidgets()

        QtWidgets.QApplication.processEvents()

    def highlightDrivingAxis(self, detect_only=False):
        if not detect_only:
            self.currentStep = 1
            self.setupStage = 0
            self._hideSetupWidgets()
        import pivy.coin as coin

        App.Console.PrintMessage("\n Highlight Driving Axis \n")

        # Remove previous highlight
        try:
            if hasattr(self, "axisGraphic"):
                self.view.getSceneGraph().removeChild(self.axisGraphic)
        except Exception:
            pass

        root = self.view.getSceneGraph()

        # Define joint handlers

        joint_handlers = {
            "Revolute": self._extract_revolute_axis,
            "Slider": self._extract_slider_axis,
            "Cylindrical": self._extract_cylindrical_axis,
            "Fixed": self._extract_fixed_axis,
        }

        # Find the first joint

        found_joint = None
        found_type = None
        axis = None
        origin = None

        for obj in self.doc.Objects:
            # Try to get joint type
            joint_type = None
            for prop in ["JointType", "Type", "JointTypeId"]:
                if hasattr(obj, prop):
                    val = getattr(obj, prop)
                    if val is not None:
                        joint_type = str(val)
                    break

            # If still None, try checking name and references
            if not joint_type:
                if "Joint" in obj.Name or "Joint" in obj.Label:
                    if hasattr(obj, "Reference1") or hasattr(obj, "Reference2"):
                        # Try to determine type from other properties
                        if hasattr(obj, "JointType"):
                            joint_type = str(obj.JointType)
                        else:
                            joint_type = "Unknown"
                else:
                    continue

            # Skip if still None
            if joint_type is None:
                continue

            App.Console.PrintMessage(f"Checking object: {obj.Name} - Type: {joint_type}\n")

            # Find matching handler
            handler = None
            matched_type = None
            for known_type in joint_handlers:
                # Safely check if joint_type contains known_type or vice versa
                if joint_type is not None and known_type is not None:
                    if known_type.lower() in joint_type.lower() or joint_type.lower() in known_type.lower():
                        handler = joint_handlers[known_type]
                        matched_type = known_type
                        break

            if handler is None:
                App.Console.PrintMessage(f"Skipping unknown joint: {obj.Name} (Type: {joint_type})\n")
                continue

            # Extract axis and origin using the handler
            try:
                axis, origin = handler(obj)
                if axis is not None and origin is not None:
                    found_joint = obj
                    found_type = matched_type
                    break
            except Exception as e:
                App.Console.PrintError(f"Error extracting from {obj.Name}: {e}\n")
                continue

        # If no joint found, show error

        if found_joint is None:
            if detect_only:
                return False
            self.assistantStep(
                1,
                6,
                "⚠️ No Driving Joint Found",
                """
                <b>⚠️ No detectable joint found.</b><br><br>

                I could not find a revolute, slider, or cylindrical joint.<br><br>

                Please ensure:<br>
                • You have created at least one joint<br>
                • The joint type is supported<br><br>

                <b>Supported types:</b> Revolute, Slider, Cylindrical<br><br>

                Click <b>"Recheck"</b> to scan again.
                """
            )
            self.RecheckButton.setText("Recheck axis")
            self._safeDisconnect(self.RecheckButton)
            self.RecheckButton.clicked.connect(self.recheckJoints)
            self.RecheckButton.show()
            return

        # Normalize axis

        if axis.Length > 0:
            axis.normalize()
        else:
            axis = App.Vector(0, 0, 1)

        if detect_only:
            # Detection only (used by the setup steps): store the joint
            # without drawing anything or changing the assistant text.
            self.currentJoint = found_joint
            self.currentJointType = found_type
            self.currentAxis = axis
            self.currentOrigin = origin
            return True

        App.Console.PrintMessage(f"FOUND JOINT: {found_joint.Name}\n")
        App.Console.PrintMessage(f"Type: {found_type}\n")
        App.Console.PrintMessage(f"Origin: {origin}\n")
        App.Console.PrintMessage(f"Axis: {axis}\n")

        # Create the axis line in 3D view

        length = 300
        p1 = origin - axis * (length / 2)
        p2 = origin + axis * (length / 2)

        sep = coin.SoSeparator()

        # Color based on joint type
        colors = {
            "Revolute": (0.0, 0.45, 1.0),    # Blue
            "Slider": (0.0, 1.0, 0.45),      # Green
            "Cylindrical": (1.0, 0.45, 0.0), # Orange
            "Fixed": (1.0, 0.0, 0.0),        # Red
        }
        color = colors.get(found_type, (0.0, 0.45, 1.0))

        material = coin.SoMaterial()
        material.diffuseColor = color
        material.emissiveColor = color

        drawStyle = coin.SoDrawStyle()
        drawStyle.lineWidth = 5

        coords = coin.SoCoordinate3()
        coords.point.setValues(
            0,
            2,
            [
                (p1.x, p1.y, p1.z),
                (p2.x, p2.y, p2.z),
            ],
        )

        line = coin.SoLineSet()
        sep.addChild(material)
        sep.addChild(drawStyle)
        sep.addChild(coords)
        sep.addChild(line)

        root.addChild(sep)
        self.axisGraphic = sep

        # Store joint info for later use

        self.currentJoint = found_joint
        self.currentJointType = found_type
        self.currentAxis = axis
        self.currentOrigin = origin

        # Update Assistant

        joint_type_display = {
            "Revolute": "Revolute Joint (Rotation Axis)",
            "Slider": "Slider Joint (Translation Direction)",
            "Cylindrical": "Cylindrical Joint (Combined Axis)",
            "Fixed": "Fixed Joint (No Motion)",
        }.get(found_type, "Driving Axis")

        self.assistantStep(
            2,
            6,
            f"{joint_type_display} Detected",
            f"""
            I have highlighted the detected axis.<br><br>

            <b>Joint Name:</b> {found_joint.Label}<br>
            <b>Joint Type:</b> {found_type}<br><br>

            <b>Axis Direction:</b><br>
            [{axis.x:.6f}, {axis.y:.6f}, {axis.z:.6f}]<br><br>

            <b>Origin Position:</b><br>
            [{origin.x:.6f}, {origin.y:.6f}, {origin.z:.6f}] mm<br><br>

            <b>Connected Bodies:</b><br>
            • {self._get_joint_body(found_joint, 1)}<br>
            • {self._get_joint_body(found_joint, 2)}<br><br>

            <b>Is this axis correct?</b>
            """
        )

        self.highlightAxisButton.setText("Confirm Axis")
        self.highlightAxisButton.show()
        self.RecheckButton.hide()
        self.updateBackButtonState()

    # JOINT EXTRACTION HELPERS

    def _extract_revolute_axis(self, obj):
        """Extract axis and origin from a Revolute joint"""

        # Try to get from Reference2 (common for revolute)
        try:
            if hasattr(obj, "Reference2"):
                ref = obj.Reference2
                if isinstance(ref, (list, tuple)) and len(ref) > 0:
                    body = ref[0]
                    if isinstance(body, (list, tuple)):
                        body = body[0]

                    # Try to get face from reference
                    if len(ref) > 1 and isinstance(ref[1], (list, tuple)):
                        face_name = ref[1][0]
                        if hasattr(body, "Shape"):
                            face = body.Shape.getElement(face_name)
                            origin = face.CenterOfMass
                            # Axis is along the face normal (cylindrical face)
                            # For revolute, we need the axis of the cylindrical face
                            if hasattr(face, "Surface") and hasattr(face.Surface, "Axis"):
                                axis = face.Surface.Axis
                            else:
                                # Fallback: use placement Z-axis
                                if hasattr(obj, "Placement"):
                                    axis = obj.Placement.Rotation.multVec(App.Vector(0, 0, 1))
                                else:
                                    axis = App.Vector(0, 0, 1)
                            return axis, origin
        except Exception as e:
            App.Console.PrintMessage(f"Revolute extraction (Reference2): {e}\n")

        # Fallback: use placement
        if hasattr(obj, "Placement"):
            origin = obj.Placement.Base
            axis = obj.Placement.Rotation.multVec(App.Vector(0, 0, 1))
            return axis, origin
        elif hasattr(obj, "Placement2"):
            origin = obj.Placement2.Base
            axis = obj.Placement2.Rotation.multVec(App.Vector(0, 0, 1))
            return axis, origin

        return App.Vector(0, 0, 1), App.Vector(0, 0, 0)

    def _extract_slider_axis(self, obj):
        """Extract axis and origin from a Slider joint"""

        # Slider joints: axis is the translation direction
        try:
            if hasattr(obj, "Placement"):
                origin = obj.Placement.Base
                axis = obj.Placement.Rotation.multVec(App.Vector(0, 0, 1))
                return axis, origin
            elif hasattr(obj, "Placement1"):
                origin = obj.Placement1.Base
                axis = obj.Placement1.Rotation.multVec(App.Vector(0, 0, 1))
                return axis, origin
        except:
            pass

        # Try to get from reference
        try:
            if hasattr(obj, "Reference1"):
                ref = obj.Reference1
                if isinstance(ref, (list, tuple)) and len(ref) > 0:
                    body = ref[0]
                    if isinstance(body, (list, tuple)):
                        body = body[0]
                    if hasattr(body, "Shape"):
                        origin = body.Shape.CenterOfMass
                        # Axis from placement
                        if hasattr(body, "Placement"):
                            axis = body.Placement.Rotation.multVec(App.Vector(0, 0, 1))
                        else:
                            axis = App.Vector(0, 0, 1)
                        return axis, origin
        except:
            pass

        return App.Vector(0, 0, 1), App.Vector(0, 0, 0)

    def _extract_cylindrical_axis(self, obj):
        """Extract axis and origin from a Cylindrical joint"""

        # Cylindrical joints have both rotation and translation along the same axis
        # Use similar logic to revolute
        try:
            if hasattr(obj, "Placement"):
                origin = obj.Placement.Base
                axis = obj.Placement.Rotation.multVec(App.Vector(0, 0, 1))
                return axis, origin
            elif hasattr(obj, "Placement2"):
                origin = obj.Placement2.Base
                axis = obj.Placement2.Rotation.multVec(App.Vector(0, 0, 1))
                return axis, origin
        except:
            pass

        # Try to get from reference
        try:
            if hasattr(obj, "Reference1"):
                ref = obj.Reference1
                if isinstance(ref, (list, tuple)) and len(ref) > 0:
                    body = ref[0]
                    if isinstance(body, (list, tuple)):
                        body = body[0]
                    if hasattr(body, "Shape"):
                        origin = body.Shape.CenterOfMass
                        if hasattr(body, "Placement"):
                            axis = body.Placement.Rotation.multVec(App.Vector(0, 0, 1))
                        else:
                            axis = App.Vector(0, 0, 1)
                        return axis, origin
        except:
            pass

        return App.Vector(0, 0, 1), App.Vector(0, 0, 0)

    def show_assembly_info(self=None):
        """Diagnostics dialog listing grounded parts and joint angles."""
        doc = App.ActiveDocument
        if not doc:
            return

        def get_target(ref):
            while isinstance(ref, (list, tuple)) and ref:
                ref = ref[0]
            return ref if hasattr(ref, "Label") else None

        # 1. Collect Grounded Parts
        grounded = []
        for obj in doc.Objects:
            if hasattr(obj, "ObjectToGround") or hasattr(obj, "DataObjectToGround"):
                ref = getattr(
                    obj, "ObjectToGround", getattr(obj, "DataObjectToGround", None)
                )
                target = get_target(ref)
                if target and target.Label not in grounded:
                    grounded.append(target.Label)

        # 2. Helper to Calculate Current RHR Angle
        def calc_angle(joint_obj):
            b1 = get_target(
                getattr(
                    joint_obj,
                    "Reference1",
                    getattr(joint_obj, "DataReference1", None),
                )
            )
            b2 = get_target(
                getattr(
                    joint_obj,
                    "Reference2",
                    getattr(joint_obj, "DataReference2", None),
                )
            )
            if not b1 or not b2:
                return None, None, None

            p1 = getattr(
                joint_obj,
                "DataPlacement1",
                getattr(joint_obj, "Placement1", App.Placement()),
            )
            p2 = getattr(
                joint_obj,
                "DataPlacement2",
                getattr(joint_obj, "Placement2", App.Placement()),
            )
            o1 = getattr(
                joint_obj,
                "DataOffset1",
                getattr(joint_obj, "Offset1", App.Placement()),
            )
            o2 = getattr(
                joint_obj,
                "DataOffset2",
                getattr(joint_obj, "Offset2", App.Placement()),
            )

            jcs1 = b1.Placement * p1 * o1
            jcs2 = b2.Placement * p2 * o2

            if b2.Label in grounded:
                base_jcs, moving_jcs = jcs2, jcs1
            else:
                base_jcs, moving_jcs = jcs1, jcs2

            rel_p = base_jcs.inverse() * moving_jcs
            x_moving = rel_p.Rotation.multVec(App.Vector(1, 0, 0))
            angle_deg = math.degrees(math.atan2(x_moving.y, x_moving.x))
            return angle_deg, b1, b2

        # 3. Helper to Adjust Angle and Drive 3D Viewport
        def adjust_angle(joint_obj, label_widget):
            curr_angle, b1, b2 = calc_angle(joint_obj)
            if curr_angle is None:
                return

            target_angle, ok = QtWidgets.QInputDialog.getDouble(
                dialog,
                "Set Joint Angle",
                f"Enter target angle for {joint_obj.Label} (°):",
                value=curr_angle,
                decimals=2,
            )
            if not ok:
                return

            p1 = getattr(
                joint_obj,
                "DataPlacement1",
                getattr(joint_obj, "Placement1", App.Placement()),
            )
            p2 = getattr(
                joint_obj,
                "DataPlacement2",
                getattr(joint_obj, "Placement2", App.Placement()),
            )
            o1 = getattr(
                joint_obj,
                "DataOffset1",
                getattr(joint_obj, "Offset1", App.Placement()),
            )
            o2 = getattr(
                joint_obj,
                "DataOffset2",
                getattr(joint_obj, "Offset2", App.Placement()),
            )

            if b2.Label in grounded:
                base_body, moving_body = b2, b1
                p_base, p_moving = p2, p1
                o_base, o_moving = o2, o1
            else:
                base_body, moving_body = b1, b2
                p_base, p_moving = p1, p2
                o_base, o_moving = o1, o2

            base_jcs = base_body.Placement * p_base * o_base
            moving_jcs = moving_body.Placement * p_moving * o_moving

            rel_p = base_jcs.inverse() * moving_jcs
            new_rel_rotation = App.Rotation(App.Vector(0, 0, 1), target_angle)
            new_rel_placement = App.Placement(rel_p.Base, new_rel_rotation)

            new_moving_jcs = base_jcs * new_rel_placement
            connector_offset = p_moving * o_moving
            moving_body.Placement = new_moving_jcs * connector_offset.inverse()

            doc.recompute()

            new_angle, _, _ = calc_angle(joint_obj)
            label_widget.setText(
                f"• {joint_obj.Label}: {b1.Label} ↔ {b2.Label} | Angle: {new_angle:.2f}°"
            )

        # 4. Dialog Assembly
        dialog = QtWidgets.QDialog()
        dialog.setWindowTitle("Reality Check - Assembly Diagnostics")
        dialog.resize(500, 300)

        layout = QtWidgets.QVBoxLayout(dialog)

        # Grounded Section
        layout.addWidget(QtWidgets.QLabel("<b> Grounded Parts </b>"))
        layout.addWidget(
            QtWidgets.QLabel(", ".join(grounded) if grounded else "None")
        )
        layout.addSpacing(10)

        # Joint Section
        layout.addWidget(QtWidgets.QLabel("<b> Joint Connections </b>"))

        has_joints = False
        for obj in doc.Objects:
            if hasattr(obj, "Reference1") or hasattr(obj, "DataReference1"):
                angle, b1, b2 = calc_angle(obj)
                if angle is not None:
                    has_joints = True
                    row = QtWidgets.QHBoxLayout()

                    lbl = QtWidgets.QLabel(
                        f"• {obj.Label}: {b1.Label} ↔ {b2.Label} | Angle: {angle:.2f}°"
                    )
                    btn = QtWidgets.QPushButton("Adjust Angle")

                    btn.clicked.connect(
                        lambda checked=False, j=obj, l=lbl: adjust_angle(j, l)
                    )

                    row.addWidget(lbl)
                    row.addStretch()
                    row.addWidget(btn)
                    layout.addLayout(row)

        if not has_joints:
            layout.addWidget(QtWidgets.QLabel("No joints detected."))

        layout.addStretch()

        # Close button
        btn_close = QtWidgets.QPushButton("Close")
        btn_close.setFixedWidth(80)
        btn_close.clicked.connect(dialog.accept)

        bottom_layout = QtWidgets.QHBoxLayout()
        bottom_layout.addStretch()
        bottom_layout.addWidget(btn_close)

        layout.addLayout(bottom_layout)

        dialog.exec_()

    def _extract_fixed_axis(self, obj):
        """Extract axis and origin from a Fixed joint"""

        # Fixed joints don't have an axis, but we can show the connection point
        # Use the placement or reference position

        try:
            if hasattr(obj, "Placement"):
                origin = obj.Placement.Base
                axis = App.Vector(0, 0, 1)  # No specific direction for fixed
                return axis, origin
        except:
            pass

        try:
            if hasattr(obj, "Reference1"):
                ref = obj.Reference1
                if isinstance(ref, (list, tuple)) and len(ref) > 0:
                    body = ref[0]
                    if isinstance(body, (list, tuple)):
                        body = body[0]
                    if hasattr(body, "Shape"):
                        origin = body.Shape.CenterOfMass
                        return App.Vector(0, 0, 1), origin
        except:
            pass

        return App.Vector(0, 0, 1), App.Vector(0, 0, 0)

    def _get_joint_body(self, obj, index):
        """Get the name of a body connected to a joint"""
        try:
            ref_prop = f"Reference{index}"
            if hasattr(obj, ref_prop):
                ref = getattr(obj, ref_prop)
                if isinstance(ref, (list, tuple)) and len(ref) > 0:
                    body = ref[0]
                    if isinstance(body, (list, tuple)):
                        body = body[0]
                    if hasattr(body, "Label"):
                        return body.Label
                    return str(body)
        except:
            pass
        return f"Body {index}"

    def highlightCentreOfMass(self, point):

        import pivy.coin as coin

        App.Console.PrintMessage(
            f"Centre of Mass = {point}\n"
        )

        # Remove previous COM highlight

        try:
            if hasattr(self, "comGraphic"):
                self.view.getSceneGraph().removeChild(
                    self.comGraphic
                )
        except Exception:
            pass

        # Root scene graph

        root = self.view.getSceneGraph()

        # Annotation keeps the COM marker and gravity
        # arrow visible above the model

        annotation = coin.SoAnnotation()

        # 1. Red COM Sphere

        com_transform = coin.SoTransform()
        com_transform.translation.setValue(
            point.x,
            point.y,
            point.z
        )

        com_material = coin.SoMaterial()
        com_material.diffuseColor = (1.0, 0.0, 0.0)
        com_material.emissiveColor = (1.0, 0.0, 0.0)

        sphere = coin.SoSphere()
        sphere.radius = 8.0

        com_sep = coin.SoSeparator()
        com_sep.addChild(com_transform)
        com_sep.addChild(com_material)
        com_sep.addChild(sphere)
        annotation.addChild(com_sep)

        # 2. Gravity direction arrow, starting AT the centre of mass


        gravity_dir = App.Vector(getattr(self, "gravity_vector", App.Vector(0, 0, -1)))
        if gravity_dir.Length < 1e-9:
            gravity_dir = App.Vector(0, 0, -1)
        gravity_dir.normalize()

        # Size the arrow from the body so it is visible on any model
        try:
            size = self.movingBody.Shape.BoundBox.DiagonalLength
        except Exception:
            size = 200.0
        shaft_length = max(size * 0.5, 60.0)
        shaft_radius = shaft_length * 0.025
        head_length = shaft_length * 0.30
        head_radius = shaft_length * 0.08

        # Build the arrow along +Y, then rotate +Y onto gravity_dir and
        # move the whole arrow so its tail sits on the centre of mass.
        q = App.Rotation(App.Vector(0, 1, 0), gravity_dir).Q  # (x, y, z, w)

        arrow_sep = coin.SoSeparator()

        arrow_tf = coin.SoTransform()
        arrow_tf.translation.setValue(point.x, point.y, point.z)
        arrow_tf.rotation.setValue(q[0], q[1], q[2], q[3])
        arrow_sep.addChild(arrow_tf)

        gravity_material = coin.SoMaterial()
        gravity_material.diffuseColor = (1.0, 0.84, 0.0)
        gravity_material.emissiveColor = (0.8, 0.6, 0.0)
        arrow_sep.addChild(gravity_material)

        shaft_sep = coin.SoSeparator()
        shaft_tf = coin.SoTransform()
        shaft_tf.translation.setValue(0, shaft_length / 2.0, 0)
        shaft_sep.addChild(shaft_tf)
        cylinder = coin.SoCylinder()
        cylinder.height = shaft_length
        cylinder.radius = shaft_radius
        shaft_sep.addChild(cylinder)
        arrow_sep.addChild(shaft_sep)

        head_sep = coin.SoSeparator()
        head_tf = coin.SoTransform()
        head_tf.translation.setValue(0, shaft_length + head_length / 2.0, 0)
        head_sep.addChild(head_tf)
        cone = coin.SoCone()
        cone.height = head_length
        cone.bottomRadius = head_radius
        head_sep.addChild(cone)
        arrow_sep.addChild(head_sep)

        annotation.addChild(arrow_sep)

        # Add to FreeCAD scene


        root.addChild(annotation)

        self.comGraphic = annotation

    @staticmethod
    def _canonicalAxis(axis):
        """Unit rotation axis with a fixed sign convention: the dominant
        component is made positive, and numerical noise (e.g. -2.2e-16) is
        removed. Positive rotation is then ALWAYS the right-hand rule about
        this vector, so +angle means the same thing on every run."""
        a = App.Vector(axis.x, axis.y, axis.z)
        if a.Length < 1e-12:
            return a
        a.normalize()
        comps = [a.x, a.y, a.z]
        k = max(range(3), key=lambda i: abs(comps[i]))
        if comps[k] < 0:
            comps = [-c for c in comps]
        return App.Vector(*[0.0 if abs(c) < 1e-9 else c for c in comps])

    def _rotationReport(self, pivot, axis, com_mm):
        """Engineering sanity check of axis / gravity / CoM. Returns
        (lines, warnings). Sign convention: right-hand rule about `axis`
        (counter-clockwise looking from the axis tip back toward the pivot)."""
        import math
        lines, warns = [], []

        g = App.Vector(getattr(self, "gravity_vector", App.Vector(0, 0, -1)))
        if g.Length < 1e-12:
            g = App.Vector(0, 0, -1)
        g.normalize()

        a = self._canonicalAxis(axis)
        r = App.Vector(
            (com_mm.x - pivot.x) / 1000.0,
            (com_mm.y - pivot.y) / 1000.0,
            (com_mm.z - pivot.z) / 1000.0,
        )

        lines.append(
            f"Rotation axis (right-hand rule): ({a.x:.3f}, {a.y:.3f}, {a.z:.3f}). "
            "Positive angle = counter-clockwise when looking from the axis tip "
            "back toward the pivot."
        )

        g_perp = g - a * a.dot(g)
        r_perp = r - a * a.dot(r)

        if g_perp.Length < 1e-3:
            warns.append("Gravity is parallel to the rotation axis, so gravity cannot make this pendulum swing.")
        if r_perp.Length < 1e-6:
            warns.append("The centre of mass lies on the rotation axis, so there is no gravity torque.")
        if warns:
            return lines, warns

        e = App.Vector(g_perp); e.normalize()
        rp = App.Vector(r_perp); rp.normalize()
        ang = math.degrees(math.atan2(a.dot(e.cross(rp)), e.dot(rp)))
        torque = a.dot(r.cross(g))  # per unit (mass * |g|); sign = initial direction

        lines.append(f"Angle from the hanging (stable) position: {ang:+.1f} deg.")
        if abs(ang) < 0.5:
            warns.append("At rest in the stable hanging position, so it will NOT swing. Set a tilt angle.")
        elif abs(abs(ang) - 180.0) < 0.5:
            warns.append("Perfectly inverted (unstable equilibrium); it will only fall if disturbed. Use a small offset from 180 deg.")
        else:
            direction = "POSITIVE (+)" if torque > 0 else "NEGATIVE (-)"
            lines.append(f"Gravity will initially rotate the body in the {direction} direction.")
        return lines, warns

    @staticmethod
    def _safeDisconnect(button):
        """Disconnect all slots from button.clicked without the red
        'Failed to disconnect' RuntimeWarning when nothing is connected."""
        import warnings
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            try:
                button.clicked.disconnect()
            except (TypeError, RuntimeError):
                pass

    def showInitialBodyState(self):
        self.currentStep = 2

        # The Confirm Axis button is only needed in the axis step
        self.highlightAxisButton.hide()

        App.Console.PrintMessage("\n Initial Body State \n")

        # Get the moving body


        body = self.movingBody

        App.Console.PrintMessage(
            f"Moving Body = {body.Name}\n"
        )

        # Calculate centre of mass


        shape = body.Shape

        globalCOM = None

        try:
            # Try the actual Body shape first
            globalCOM = shape.CenterOfMass

            App.Console.PrintMessage(
                f"Body Shape COM = {globalCOM}\n"
            )

        except Exception:

            # Body.Shape may be a Compound.
            # Calculate the COM from all solids.
            if hasattr(shape, "Solids") and len(shape.Solids) > 0:

                totalVolume = 0.0
                weightedCOM = App.Vector(0, 0, 0)

                for solid in shape.Solids:

                    volume = solid.Volume
                    com = solid.CenterOfMass

                    weightedCOM += com * volume
                    totalVolume += volume

                if totalVolume > 0:

                    globalCOM = weightedCOM / totalVolume

                    App.Console.PrintMessage(
                        f"Calculated Body COM = {globalCOM}\n"
                    )

        if globalCOM is None:

            App.Console.PrintError(
                "Unable to determine centre of mass.\n"
            )

            return
        # FreeCAD uses mm
        # DAP3D uses metres

        r = [
            globalCOM.x / 1000.0,
            globalCOM.y / 1000.0,
            globalCOM.z / 1000.0
        ]

        # Centre of mass relative to the body's own local coordinate system


        localCOM = body.Placement.inverse().multVec(globalCOM)

        App.Console.PrintMessage(
            f"Centre of Mass (local to body) = ({localCOM.x:.4f}, {localCOM.y:.4f}, {localCOM.z:.4f}) mm\n"
        )

        self.bodyCOM_local = localCOM   # App.Vector, in the body's own frame, still in mm

        # Get initial orientation


        q = body.Placement.Rotation.Q

        # FreeCAD:
        # Q = (x, y, z, w)
        #
        # DAP3D:
        # p = (e0, e1, e2, e3)
        # where scalar comes first

        p = [
            q[3],
            q[0],
            q[1],
            q[2]
        ]

        App.Console.PrintMessage(
            f"COM = {globalCOM}\n"
        )

        App.Console.PrintMessage(
            f"R = {r}\n"
        )

        App.Console.PrintMessage(
            f"P = {p}\n"
        )

        # Highlight centre of mass

        self.highlightCentreOfMass(globalCOM)

        # Store for later steps / DAP3D export


        Rm = body.Placement.Rotation.toMatrix()
        self.bodyR3x3 = [
            [Rm.A11, Rm.A12, Rm.A13],
            [Rm.A21, Rm.A22, Rm.A23],
            [Rm.A31, Rm.A32, Rm.A33],
        ]
        self.bodyCOM_mm = globalCOM   # App.Vector, still in mm
        self.bodyR = r                # [x,y,z] in metres (DAP3D units)
        self.bodyP = p                # [e0,e1,e2,e3] Euler parameters

        # Untilted (actual FreeCAD) state, kept so a tilt angle can be
        # re-applied from scratch each time and so Jp uses the real geometry.
        self._baseCOM_mm = App.Vector(globalCOM.x, globalCOM.y, globalCOM.z)
        self._baseR3x3 = [row[:] for row in self.bodyR3x3]
        self._baseRotation = App.Rotation(body.Placement.Rotation)
        self.tiltAngleDeg = 0.0

        try:
            _ax, _pv = getattr(self, "currentAxis", None), getattr(self, "currentOrigin", None)
            if _ax is not None and _pv is not None:
                _l, _w = self._rotationReport(_pv, _ax, globalCOM)
                for _x in _l:
                    App.Console.PrintMessage(f"[Rotation] {_x}\n")
                for _x in _w:
                    App.Console.PrintWarning(f"[Rotation] {_x}\n")
        except Exception as e:
            App.Console.PrintWarning(f"[Rotation] check skipped: {e}\n")

        # Update Assistant


        self.assistantStatus.setText(
            "<b>Step 3 of 6</b><br><br>"
            "<b>Initial Body State</b><br><br>"
            f"I identified <b>{body.Label}</b> as the moving body.<br><br>"
            "The first DAP3D input is the body's initial "
            "position and orientation.<br><br>"
            "<b>Centre of Mass</b><br>"
            f"R = [{r[0]:.6f}, {r[1]:.6f}, {r[2]:.6f}] m<br><br>"
            "<b>Euler Parameters</b><br>"
            f"P = [{p[0]:.6f}, {p[1]:.6f}, "
            f"{p[2]:.6f}, {p[3]:.6f}]<br><br>"
            "The highlighted point represents the body's "
            "centre of mass.<br><br>"
            "<b>Is this correct?</b>"
        )

        self.assistantButtonYes.show()
        self.assistantButtonNo.show()

        # Remove previous connections
        try:
            self._safeDisconnect(self.assistantButtonYes)
        except TypeError:
            pass

        try:
            self._safeDisconnect(self.assistantButtonNo)
        except TypeError:
            pass

        # Connect buttons
        self.assistantButtonYes.clicked.connect(
            self.confirmInitialBodyState
        )

        self.assistantButtonNo.clicked.connect(
            self.recalculateInitialBodyState
        )

    def confirmInitialBodyState(self):

        App.Console.PrintMessage(
            "Initial body state confirmed.\n"
        )

        self.assistantButtonYes.hide()
        self.assistantButtonNo.hide()
        if hasattr(self, "tiltButton"):
            self.tiltButton.hide()

        # Move to mass properties


        self.showMassProperties()

    # SETUP STEPS (before the axis step): gravity -> tilt -> material


    def _hideSetupWidgets(self):
        for w in (self.setupActionButton, self.setupConfirmButton, self.tiltWidget,
                  self.setupBodyCombo):
            w.hide()

    def _setupEnter(self, stage):
        """Common screen reset for the three setup steps."""
        self.currentStep = 0
        self.setupStage = stage
        self.assistantTitle.setText(
            f"<h2>🤖 Simulation Assistant</h2><h3>Setup {stage} of 3</h3>"
        )
        self.highlightAxisButton.hide()
        self.RecheckButton.hide()
        self.infoButton.hide()
        self.assistantButtonYes.hide()
        self.assistantButtonNo.hide()
        self.exportCsvButton.hide()
        self._hideSwingWidgets()
        self._hideSetupWidgets()
        self.setupConfirmButton.setEnabled(True)
        self.updateBackButtonState()

    def _ensureAxisDetected(self, force=False):
        """Find the joint axis/pivot without touching the UI (needed to tilt)."""
        if getattr(self, "movingBody", None) is None:
            return False
        if (not force and getattr(self, "_axisSetupDone", False)
                and getattr(self, "currentAxis", None) is not None):
            return True
        ok = bool(self.highlightDrivingAxis(detect_only=True))
        self._axisSetupDone = ok
        return ok

    def _hangingAngle(self, pivot, axis, com_mm):
        """Signed angle (deg) of the centre of mass from the stable hanging
        position, right-hand rule about the (canonical) axis. None if undefined."""
        import math
        g = App.Vector(getattr(self, "gravity_vector", App.Vector(0, 0, -1)))
        if g.Length < 1e-12:
            g = App.Vector(0, 0, -1)
        g.normalize()
        a = self._canonicalAxis(axis)
        r = App.Vector(com_mm.x - pivot.x, com_mm.y - pivot.y, com_mm.z - pivot.z)
        g_perp = g - a * a.dot(g)
        r_perp = r - a * a.dot(r)
        if g_perp.Length < 1e-3 or r_perp.Length < 1e-6:
            return None
        e = App.Vector(g_perp); e.normalize()
        rp = App.Vector(r_perp); rp.normalize()
        return math.degrees(math.atan2(a.dot(e.cross(rp)), e.dot(rp)))

    def updateGravityArrow(self):
        """Redraw the CoM marker + gravity arrow on the CURRENT pose of the
        moving body, so the arrow always starts exactly at its centre of mass."""
        body = getattr(self, "movingBody", None)
        if body is None:
            return
        try:
            com = body.Shape.CenterOfMass
        except Exception as e:
            App.Console.PrintWarning(f"[Gravity arrow] no CoM: {e}\n")
            return
        self.highlightCentreOfMass(com)
        try:
            Gui.updateGui()
        except Exception:
            pass

    def setGravity(self, vec):
        v = App.Vector(vec.x, vec.y, vec.z)
        if v.Length < 1e-12:
            v = App.Vector(0, 0, -1)
        v.normalize()
        self.gravity_vector = v
        TaskAssemblyCreateSimulation.gravity_vector = v
        App.Console.PrintMessage(f"Active Gravity Direction: {v}\n")

    # Setup 1: gravity

    def showGravitySetup(self):
        self._setupEnter(1)
        if not self._ensureAxisDetected(force=True):
            self.assistantStatus.setText(
                "<b>Setup 1 of 3 – Gravity direction</b><br><br>"
                "⚠️ I could not find a revolute/slider/cylindrical joint, so I cannot "
                "place the pendulum yet. Add a joint and go back one step to re-analyse."
            )
            return
        g = getattr(self, "gravity_vector", App.Vector(0, 0, -1))
        self.assistantStatus.setText(
            "<b>Setup 1 of 3 – Gravity direction</b><br><br>"
            "The yellow arrow starts at the pendulum's centre of mass and shows the "
            "direction gravity pulls.<br><br>"
            f"<b>Current direction:</b> [{g.x:.3f}, {g.y:.3f}, {g.z:.3f}]<br><br>"
            "Press <b>Set Gravity Direction</b> to change it. The arrow updates immediately."
        )
        self.setupActionButton.setText("🌍 Set Gravity Direction...")
        self._safeDisconnect(self.setupActionButton)
        self.setupActionButton.clicked.connect(self.chooseGravityDirection)
        self.setupActionButton.show()
        self.setupConfirmButton.setText("✓ Confirm Gravity")
        self._safeDisconnect(self.setupConfirmButton)
        self.setupConfirmButton.clicked.connect(self.showTiltSetup)
        self.setupConfirmButton.show()
        self.updateGravityArrow()

    def chooseGravityDirection(self):
        dialog = GravityDirectionDialog(Gui.getMainWindow())
        if dialog.exec_() == QtWidgets.QDialog.Accepted:
            self.setGravity(dialog.get_gravity_vector())
        self.showGravitySetup()

    # Setup 2: tilt

    def showTiltSetup(self):
        self._setupEnter(2)
        if not self._ensureAxisDetected():
            self.assistantStatus.setText(
                "<b>Setup 2 of 3 – Tilt angle</b><br><br>"
                "⚠️ No joint axis found. Go back and re-analyse the assembly."
            )
            return
        try:
            ang = self._hangingAngle(self.currentOrigin, self.currentAxis,
                                     self.movingBody.Shape.CenterOfMass)
        except Exception:
            ang = None
        val = 0.0 if ang is None else max(-180.0, min(180.0, round(ang, 1)))
        for w, v in ((self.tiltSlider, int(round(val * 10))), (self.tiltSpin, val)):
            w.blockSignals(True)
            w.setValue(v)
            w.blockSignals(False)
        self.tiltWidget.show()
        self.setupConfirmButton.setText("✓ Confirm Tilt")
        self._safeDisconnect(self.setupConfirmButton)
        self.setupConfirmButton.clicked.connect(self.showMaterialSetup)
        self.setupConfirmButton.show()
        self._refreshTiltStatus()
        self.updateGravityArrow()

    def _refreshTiltStatus(self):
        try:
            com = self.movingBody.Shape.CenterOfMass
            lines, warns = self._rotationReport(self.currentOrigin, self.currentAxis, com)
        except Exception as e:
            lines, warns = [], [f"Could not evaluate the pose: {e}"]
        html = (
            "<b>Setup 2 of 3 – Tilt angle</b><br><br>"
            "Drag the slider or type an angle. The pendulum in the 3D view moves "
            "immediately and the gravity arrow stays attached to its centre of mass.<br><br>"
            + "".join(f"{l}<br><br>" for l in lines)
            + "".join(f"<b>⚠ {w}</b><br><br>" for w in warns)
            + "<i>The model returns to its original pose when you close the assistant.</i>"
        )
        self.assistantStatus.setText(html)
        for l in lines:
            App.Console.PrintMessage(f"[Rotation] {l}\n")
        for w in warns:
            App.Console.PrintWarning(f"[Rotation] {w}\n")

    def _moveBodyToAngle(self, target_deg):
        """Rotate the real FreeCAD body about the joint axis (through the pivot)
        so its angle from the hanging position equals target_deg."""
        body = self.movingBody
        axis = self._canonicalAxis(self.currentAxis)
        pivot = App.Vector(self.currentOrigin.x, self.currentOrigin.y, self.currentOrigin.z)
        ang0 = self._hangingAngle(pivot, axis, body.Shape.CenterOfMass)
        if ang0 is None:
            return False
        delta = target_deg - ang0
        if abs(delta) > 1e-6:
            rot = App.Rotation(axis, delta)
            about_pivot = App.Placement(App.Vector(0, 0, 0), rot, pivot)
            body.Placement = about_pivot.multiply(body.Placement)
            self.doc.recompute()
            try:
                Gui.updateGui()
            except Exception:
                pass
            ang1 = self._hangingAngle(pivot, axis, body.Shape.CenterOfMass)
            if ang1 is not None and abs(ang1 - target_deg) > 0.5:
                App.Console.PrintWarning(
                    f"[Tilt] requested {target_deg:.1f} deg but the model is at {ang1:.1f} deg "
                    "(the assembly solver moved it).\n"
                )
        return True

    def _applyTilt(self, val):
        self._moveBodyToAngle(val)
        self.updateGravityArrow()
        self._refreshTiltStatus()

    def _onTiltSlider(self, v):
        if getattr(self, "_tiltBusy", False):
            return
        self._tiltBusy = True
        try:
            val = v / 10.0
            self.tiltSpin.blockSignals(True)
            self.tiltSpin.setValue(val)
            self.tiltSpin.blockSignals(False)
            self._applyTilt(val)
        finally:
            self._tiltBusy = False

    def _onTiltSpin(self, val):
        if getattr(self, "_tiltBusy", False):
            return
        self._tiltBusy = True
        try:
            self.tiltSlider.blockSignals(True)
            self.tiltSlider.setValue(int(round(val * 10)))
            self.tiltSlider.blockSignals(False)
            self._applyTilt(val)
        finally:
            self._tiltBusy = False

    # Setup 3: material

    def _bodyList(self):
        """Every body that should get a material: all assembly components plus
        the grounded and moving bodies."""
        bodies = list(getattr(self, "assemblyBodies", []) or [])
        for b in (getattr(self, "groundedBody", None), getattr(self, "movingBody", None)):
            if b is not None and b not in bodies:
                bodies.append(b)
        return bodies

    @staticmethod
    def _parseDensity(raw):
        """Density value from FreeCAD (number, quantity or string) in kg/mm^3."""
        if raw is None:
            return None
        if hasattr(raw, "getValueAs"):
            try:
                return raw.getValueAs("kg/m^3") / 1e9
            except Exception:
                pass
        if isinstance(raw, str):
            t = raw.strip().lower()
            try:
                num_v = float(t.split()[0])
            except Exception:
                return None
            if "kg/m^3" in t or "kg/m3" in t:
                return num_v / 1e9
            if "g/cm^3" in t or "g/cm3" in t:
                return num_v * 1e-6
            return num_v / 1e9 if num_v > 1.0 else num_v
        try:
            v = float(raw)
        except Exception:
            return None
        return v / 1e9 if v > 1.0 else v

    def _detectMaterial(self, body=None):
        """(density kg/mm^3, name) from a body's ShapeMaterial (also looks at the
        linked object, child solids and the Tip), or (None, None)."""
        if body is None:
            body = self.movingBody
        holders = [body]
        try:
            linked = body.getLinkedObject(True)
            if linked is not None and linked not in holders:
                holders.append(linked)
        except Exception:
            pass
        for parent in list(holders):
            for child in getattr(parent, "Group", []) or []:
                if child not in holders:
                    holders.append(child)
            tip = getattr(parent, "Tip", None)
            if tip is not None and tip not in holders:
                holders.append(tip)

        found_name = None
        for h in holders:
            try:
                sm = getattr(h, "ShapeMaterial", None)
            except Exception:
                continue
            if sm is None:
                continue
            name = getattr(sm, "Name", None) or getattr(sm, "Label", None)
            density = None
            try:
                density = self._parseDensity(sm.Properties.get("Density", None))
            except Exception:
                pass
            if density is None:
                try:
                    density = self._parseDensity(sm.getPhysicalValue("Density"))
                except Exception:
                    pass
            if density is not None:
                return density, name
            if name and not found_name:
                found_name = name
        return None, found_name

    def showMaterialSetup(self):
        self._setupEnter(3)
        bodies = self._bodyList()
        manual = getattr(self, "_materialManual", None)
        if not isinstance(manual, dict):
            manual = {}
            self._materialManual = manual
        moving = getattr(self, "movingBody", None)
        grounded = getattr(self, "groundedBody", None)

        self._materials = {}
        lines = []
        all_ok = bool(bodies)
        for b in bodies:
            if b.Name in manual:
                d, n = manual[b.Name]
                src = " (manual)"
            else:
                d, n = self._detectMaterial(b)
                src = ""
            self._materials[b.Name] = (d, n)
            role = "moving" if b is moving else ("fixed" if b is grounded else "body")
            if d is None:
                all_ok = False
                lines.append(f"• <b>{b.Label}</b> ({role}): ⚠️ no material found")
            else:
                lines.append(
                    f"• <b>{b.Label}</b> ({role}): {n or 'Unnamed'}{src}, "
                    f"{d * 1e9:.1f} kg/m³"
                )

        hint = (
            "All bodies have a material. Confirm to continue."
            if all_ok else
            "Select a body below and press <b>Enter Material Manually</b> for any body "
            "marked ⚠️."
        )
        self.assistantStatus.setText(
            "<b>Setup 3 of 3 – Materials</b><br><br>"
            "A material is needed for every body in the assembly.<br><br>"
            + "<br>".join(lines) + "<br><br>" + hint
        )

        # Body selector for the manual entry button
        prev = self.setupBodyCombo.currentData()
        self.setupBodyCombo.blockSignals(True)
        self.setupBodyCombo.clear()
        for b in bodies:
            self.setupBodyCombo.addItem(b.Label, b.Name)
        if prev is not None:
            idx = self.setupBodyCombo.findData(prev)
            if idx >= 0:
                self.setupBodyCombo.setCurrentIndex(idx)
        self.setupBodyCombo.blockSignals(False)
        self.setupBodyCombo.show()

        self.setupActionButton.setText("✏️ Enter Material Manually")
        self._safeDisconnect(self.setupActionButton)
        self.setupActionButton.clicked.connect(self._enterMaterialSetup)
        self.setupActionButton.show()
        self.setupConfirmButton.setText("✓ Confirm Materials")
        self._safeDisconnect(self.setupConfirmButton)
        self.setupConfirmButton.clicked.connect(self.confirmMaterialSetup)
        self.setupConfirmButton.setEnabled(all_ok)
        self.setupConfirmButton.show()

    def _enterMaterialSetup(self):
        body_name = self.setupBodyCombo.currentData()
        body = next((b for b in self._bodyList() if b.Name == body_name), None)
        if body is None:
            return
        density, name = self._materials.get(body.Name, (None, None))
        dialog = MaterialManualInputDialog(
            self.form,
            current_density_kg_m3=(density * 1e9) if density else 7850.0,
            current_name=name or "",
        )
        if dialog.exec_():
            n, d = dialog.get_material()
            self._materialManual[body.Name] = (d, n)
            App.Console.PrintMessage(
                f"[Manual material] {body.Label}: '{n}' at {d * 1e9:.2f} kg/m^3\n"
            )
        self.showMaterialSetup()

    def confirmMaterialSetup(self):
        mats = getattr(self, "_materials", {}) or {}
        if not mats or any(d is None for d, _ in mats.values()):
            return
        self._bodyMaterials = dict(mats)
        self._chosenMaterial = mats.get(self.movingBody.Name)  # used by the mass step
        for b in self._bodyList():
            d, n = mats[b.Name]
            App.Console.PrintMessage(f"Material confirmed: {b.Label} = {n} ({d} kg/mm^3)\n")
        self._hideSetupWidgets()
        self.setupStage = 0
        self.highlightDrivingAxis()

    @staticmethod
    def _mat3_transpose(R):
        return [[R[j][i] for j in range(3)] for i in range(3)]

    @staticmethod
    def _mat3_mult(A, B):
        return [[sum(A[i][k] * B[k][j] for k in range(3)) for j in range(3)] for i in range(3)]

    @staticmethod
    def _mat3_vec(R, v):
        return [sum(R[i][k] * v[k] for k in range(3)) for i in range(3)]

    def showMassProperties(self):
        self.currentStep = 3

        App.Console.PrintMessage(
            "\n Mass Properties \n"
        )

        # Get moving body


        body = self.movingBody

        if body is None:
            App.Console.PrintError(
                "No moving body detected.\n"
            )
            return

        if getattr(self, "_chosenMaterial", None) is None:
            # Material is chosen in Setup 3; send the user there if it is missing.
            self.showMaterialSetup()
            return

        App.Console.PrintMessage(
            f"Moving Body = {body.Name}\n"
        )

        shape = body.Shape

        # Volume


        volume_mm3 = shape.Volume

        App.Console.PrintMessage(
            f"Volume = {volume_mm3} mm^3\n"
        )

        # Raw geometric inertia (mm^5, no density yet).
        # Kept separate from density so a manual density entry can be
        # applied later without re-reading the shape.

        inertia_geom = None

        if len(shape.Solids) > 0:
            try:
                inertia_geom = shape.Solids[0].MatrixOfInertia
            except Exception as e:
                App.Console.PrintError(
                    f"Inertia extraction failed: {e}\n"
                )

        # Material density (auto-detect)


        density = None
        mat_name = None

        try:
            material = body.ShapeMaterial

            if material is not None:
                properties = material.Properties

                density_string = properties.get("Density", None)

                if density_string is not None:
                    if isinstance(density_string, str):
                        density = float(density_string.split()[0])
                    else:
                        density = float(density_string)

                mat_name = getattr(material, "Name", None) or getattr(material, "Label", None)

        except Exception as e:
            App.Console.PrintError(
                f"Density extraction failed: {e}\n"
            )

        App.Console.PrintMessage(
            f"Density = {density} kg/mm^3, Material name = {mat_name}\n"
        )

        _chosen = getattr(self, "_chosenMaterial", None)
        if _chosen is not None:
            density, mat_name = _chosen
            App.Console.PrintMessage(
                f"Using material chosen in setup: {mat_name} ({density} kg/mm^3)\n"
            )

        # Keep the raw geometry so a different density can be applied
        # without recomputing the shape's volume/inertia.
        self._massVolume_mm3 = volume_mm3
        self._massInertiaGeom = inertia_geom

        self._renderMassProperties(density, mat_name)

    def _renderMassProperties(self, density, mat_name):
        """Compute mass/inertia from the given density and display Step 4.
        density is in kg/mm^3, or None if not known. Called both from the
        auto-detect path in showMassProperties and from a manual override.
        """

        body = self.movingBody
        volume_mm3 = self._massVolume_mm3
        inertia = self._massInertiaGeom

        # Mass


        mass = volume_mm3 * density if density is not None else None

        App.Console.PrintMessage(
            f"Mass = {mass} kg\n"
        )

        # Convert inertia to kg m^2


        if inertia is not None and density is not None:

            conversion = density * 1e-6

            Ixx = inertia.A11 * conversion
            Ixy = inertia.A12 * conversion
            Ixz = inertia.A13 * conversion

            Iyx = inertia.A21 * conversion
            Iyy = inertia.A22 * conversion
            Iyz = inertia.A23 * conversion

            Izx = inertia.A31 * conversion
            Izy = inertia.A32 * conversion
            Izz = inertia.A33 * conversion

        else:

            Ixx = Ixy = Ixz = 0.0
            Iyx = Iyy = Iyz = 0.0
            Izx = Izy = Izz = 0.0

        # Log inertia components


        App.Console.PrintMessage(f"Jxx = {Ixx} kg m^2\n")
        App.Console.PrintMessage(f"Jxy = {Ixy} kg m^2\n")
        App.Console.PrintMessage(f"Jxz = {Ixz} kg m^2\n")
        App.Console.PrintMessage(f"Jyy = {Iyy} kg m^2\n")
        App.Console.PrintMessage(f"Jyz = {Iyz} kg m^2\n")
        App.Console.PrintMessage(f"Jzz = {Izz} kg m^2\n")

        # Store for later steps / DAP3D export.
        #
        # Ixx..Izz are about the centre of mass in global axes. DAP3D's
        # Body.Jp must be about the centre of mass in body-fixed
        # (xi-eta-zeta) axes, so rotate with the rotation stored in
        # showInitialBodyState (self.bodyR3x3).

        self.bodyDensity = density
        self.bodyVolume = volume_mm3
        self.bodyMass = mass
        self.bodyMaterialName = mat_name

        if mass is not None and hasattr(self, "bodyR") and hasattr(self, "bodyR3x3"):
            I_origin = [
                [Ixx, Ixy, Ixz],
                [Iyx, Iyy, Iyz],
                [Izx, Izy, Izz],
            ]
            # Shape.MatrixOfInertia is already about the centre of mass (global
            # axes), so no parallel-axis correction is needed.
            I_com_global = [[I_origin[i][j] for j in range(3)] for i in range(3)]
            # Real (untilted) orientation: FreeCAD's inertia is for the actual geometry.
            R = getattr(self, "_baseR3x3", None) or self.bodyR3x3
            Rt = self._mat3_transpose(R)
            self.bodyJp = self._mat3_mult(self._mat3_mult(Rt, I_com_global), R)

            App.Console.PrintMessage(
                f"[DAP3D export] Jp (about CoM, body-fixed) = {self.bodyJp}\n"
            )
        else:
            # Fallback: at least store something rather than crashing later.
            self.bodyJp = [
                [Ixx, Ixy, Ixz],
                [Iyx, Iyy, Iyz],
                [Izx, Izy, Izz],
            ]
            if mass is not None:
                App.Console.PrintWarning(
                    "[DAP3D export] Could not correct Jp to be about the CoM in body axes "
                    "(missing bodyR/bodyR3x3 - run Step 3 first). Using raw values, which "
                    "are almost certainly wrong for DAP3D.\n"
                )

        # Display in Assistant


        mass_display = f"{mass:.9e} kg" if mass is not None else "Unknown — no material/density found"
        mat_display = mat_name if mat_name else "Not Defined"

        if mass is not None:
            body_html = f"""
            I have analysed the moving body's mass properties.<br><br>

            <b>Moving Body</b><br>
            {body.Label}<br><br>

            <b>Material</b><br>
            {mat_display}<br><br>

            <b>Mass</b><br>
            {mass_display}<br><br>

            <b>Mass Moment of Inertia Matrix</b><br><br>

            ⎡ {Ixx:.6e} &nbsp;&nbsp; {Ixy:.6e} &nbsp;&nbsp; {Ixz:.6e} ⎤<br>
            ⎢ {Iyx:.6e} &nbsp;&nbsp; {Iyy:.6e} &nbsp;&nbsp; {Iyz:.6e} ⎥<br>
            ⎣ {Izx:.6e} &nbsp;&nbsp; {Izy:.6e} &nbsp;&nbsp; {Izz:.6e} ⎦<br><br>

            <b>Units:</b> kg·m²<br><br>

            These properties will be used to define the
            body's mass and inertia properties in DAP3D.<br><br>

            <b>Are these mass properties correct?</b>
            """
        else:
            body_html = f"""
            <b>⚠️ No material/density could be found for this body.</b><br><br>

            <b>Moving Body</b><br>
            {body.Label}<br><br>

            I checked the body's ShapeMaterial property and could not read a
            density from it. This is usually because no material is assigned
            to the body (Part ▸ Material), or FreeCAD's material system
            returned something this add-in doesn't recognise.<br><br>

            Go back to the <b>Setup 3 – Material</b> step (⬅ Back) and
            choose or enter a material there.
            """

        self.assistantStep(
            4,
            6,
            "Mass Properties" if mass is not None else "⚠️ Material Not Detected",
            body_html
        )

        # Buttons


        try:
            self._safeDisconnect(self.assistantButtonYes)
        except Exception:
            pass

        try:
            self._safeDisconnect(self.assistantButtonNo)
        except Exception:
            pass

        if mass is not None:
            self.assistantButtonYes.show()
            self.assistantButtonYes.clicked.connect(self.confirmMassProperties)
        else:
            # Can't confirm without a mass - hide Yes until one is provided.
            self.assistantButtonYes.hide()

        self.assistantButtonNo.setText("🔁 Recalculate")
        self.assistantButtonNo.show()
        self.assistantButtonNo.clicked.connect(self.recalculateMassProperties)

    def confirmMassProperties(self):
        self.currentStep = 4

        App.Console.PrintMessage(
            "Mass properties confirmed.\n"
        )

        self.assistantButtonYes.hide()
        self.assistantButtonNo.hide()

        self.assistantStatus.setText(
            "<b>Step 4 of 6</b><br><br>"
            "<b>Mass Properties Confirmed ✓</b><br><br>"
            "The body's mass and inertia properties "
            "have been accepted."
        )

        self.showJointProperties()

    def showJointProperties(self):
        """Step 5: Display and confirm joint propertieS"""
        self.currentStep = 5

        App.Console.PrintMessage("\n Joint Properties \n")

        # Find all joints in the assembly


        joints = []
        for obj in self.doc.Objects:
            # Assembly joints have a JointType and two references. The assembly
            # object itself also has a "Type" property, so it is excluded here.
            if (hasattr(obj, "JointType") and hasattr(obj, "Reference1")
                    and hasattr(obj, "Reference2")):
                joints.append(obj)
                App.Console.PrintMessage(
                    f"Found joint: {obj.Name} ({obj.Label}), type = {obj.JointType}\n"
                )

        if not joints:
            # Fallback for unusual builds: anything with two references that is
            # not the assembly itself.
            for obj in self.doc.Objects:
                if (obj != self.assembly and hasattr(obj, "Reference1")
                        and hasattr(obj, "Reference2")):
                    joints.append(obj)
                    App.Console.PrintMessage(f"Found joint (fallback): {obj.Name} ({obj.Label})\n")

        # Store joints for later use


        self.detectedJoints = joints

        # Check if we found any joints


        if len(joints) == 0:
            self.assistantStep(
                5,
                6,
                "⚠️ No Joint Detected",
                """
                <b>⚠️ No Joints Found</b><br><br>

                I could not detect any joints in your assembly.<br><br>

                Please ensure:<br>
                • You have created at least one joint<br>
                • The joint is connected to the moving body<br>
                • The joint is properly defined<br><br>

                <b>Options:</b><br>
                • Click <b>"Recheck"</b> to scan again<br>
                • Click <b>"Skip"</b> to proceed with manual input
                """
            )

            # Add skip button if not already present
            if not hasattr(self, 'skipButton'):
                self.skipButton = QtWidgets.QPushButton("⏭ Skip (Manual Input)")
                self.skipButton.clicked.connect(self.skipJointStep)
                self.assistantLayout.addWidget(self.skipButton)

            self.skipButton.show()

            # Also show recheck
            self.RecheckButton.setText("Recheck joints")
            self._safeDisconnect(self.RecheckButton)
            self.RecheckButton.clicked.connect(self.recheckJoints)
            self.RecheckButton.show()

            return

        # Get properties of the first joint


        # Prefer the driving joint already identified at the axis step; else the
        # first Revolute/Slider/Cylindrical joint; else the first joint.
        joint = getattr(self, "currentJoint", None)
        if joint is None or joint not in joints:
            driving = [j for j in joints
                       if str(getattr(j, "JointType", "")) in ("Revolute", "Slider", "Cylindrical")]
            joint = (driving or joints)[0]

        joint_type = "Unknown"
        for prop_name in ["JointType", "Type", "JointTypeId"]:
            if hasattr(joint, prop_name):
                joint_type = str(getattr(joint, prop_name))
                break

        # Axis and pivot: use the real values found at the axis step (the joint
        # object's own Placement is NOT the rotation axis).
        axis = App.Vector(0, 0, 1)
        position = App.Vector(0, 0, 0)
        if getattr(self, "currentAxis", None) is None or getattr(self, "currentOrigin", None) is None:
            try:
                self.highlightDrivingAxis(detect_only=True)
            except Exception as e:
                App.Console.PrintWarning(f"[Joint] axis detection failed: {e}\n")
        if getattr(self, "currentAxis", None) is not None and getattr(self, "currentOrigin", None) is not None:
            axis = self._canonicalAxis(self.currentAxis)
            position = App.Vector(self.currentOrigin.x, self.currentOrigin.y, self.currentOrigin.z)

        # Extract connected bodies
        body1 = "Unknown"
        body2 = "Unknown"

        if hasattr(joint, "Reference1"):
            ref1 = joint.Reference1
            if isinstance(ref1, (list, tuple)) and len(ref1) > 0:
                if isinstance(ref1[0], (list, tuple)):
                    body1 = ref1[0][0].Label if hasattr(ref1[0][0], "Label") else str(ref1[0][0])
                else:
                    body1 = ref1[0].Label if hasattr(ref1[0], "Label") else str(ref1[0])

        if hasattr(joint, "Reference2"):
            ref2 = joint.Reference2
            if isinstance(ref2, (list, tuple)) and len(ref2) > 0:
                if isinstance(ref2[0], (list, tuple)):
                    body2 = ref2[0][0].Label if hasattr(ref2[0][0], "Label") else str(ref2[0][0])
                else:
                    body2 = ref2[0].Label if hasattr(ref2[0], "Label") else str(ref2[0])

        # Determine which body is the moving body
        moving_body_name = self.movingBody.Label if self.movingBody else "Unknown"

        # Display in Assistant
        self.assistantStep(
            5,
            6,
            "Joint Properties",
            f"""
            I have detected the driving joint.<br><br>

            <b>Joint Name:</b> {joint.Label}<br>
            <b>Joint Type:</b> {joint_type}<br><br>

            <b>Axis of Rotation:</b><br>
            • Direction: [{axis.x:.6f}, {axis.y:.6f}, {axis.z:.6f}]<br>
            • Position: [{position.x:.6f}, {position.y:.6f}, {position.z:.6f}] mm<br><br>

            <b>Connected Bodies:</b><br>
            • Body 1: {body1}<br>
            • Body 2: {body2}<br><br>

            <b>Moving Body:</b><br>
            • {moving_body_name}<br><br>

            <b>Is this information correct?</b>
            """
        )

        # Store joint parameters for later use

        self.jointParams = {
            'joint': joint,
            'joint_type': joint_type,
            'axis': axis,
            'position': position,
            'body1': body1,
            'body2': body2,
            'moving_body': moving_body_name
        }

        # Show buttons


        self.assistantButtonYes.show()
        self.assistantButtonNo.show()

        # Remove previous connections
        try:
            self._safeDisconnect(self.assistantButtonYes)
        except Exception:
            pass

        try:
            self._safeDisconnect(self.assistantButtonNo)
        except Exception:
            pass

        # Connect buttons
        self.assistantButtonYes.clicked.connect(self.confirmJointProperties)
        self.assistantButtonNo.clicked.connect(self.recalculateJointProperties)

        # Hide skip button if visible
        if hasattr(self, 'skipButton'):
            self.skipButton.hide()
    def recheckJoints(self):
        """Recheck joints when none were found"""

        App.Console.PrintMessage("Rechecking joints...\n")

        self.assistantStatus.setText(
            "<b>Step 5 of 6</b><br><br>"
            "⏳ Rechecking for joints..."
        )

        QtWidgets.QApplication.processEvents()

        # Call showJointProperties again
        self.showJointProperties()

    def skipJointStep(self):
        """Skip joint detection and proceed with manual input"""

        App.Console.PrintMessage("Skipping joint detection...\n")

        if hasattr(self, 'skipButton'):
            self.skipButton.hide()

        # Ask user for manual joint input
        dialog = JointManualInputDialog(self.assembly)
        if dialog.exec_():
            # Store manual joint parameters
            self.jointParams = {
                'joint': None,
                'joint_type': 'Manual Input',
                'axis': dialog.axis,
                'position': dialog.position,
                'body1': dialog.body1,
                'body2': dialog.body2,
                'moving_body': dialog.moving_body
            }

            self.confirmJointProperties()

    def confirmJointProperties(self):
        """Step 5 confirmed – proceed to Step 6"""

        App.Console.PrintMessage("Joint properties confirmed.\n")

        self.assistantButtonYes.hide()
        self.assistantButtonNo.hide()

        # Hide any skip button
        if hasattr(self, 'skipButton'):
            self.skipButton.hide()

        # Move to Step 6
        self.finalizeAssistant()

    def recalculateJointProperties(self):
        """Recalculate joint properties"""

        App.Console.PrintMessage("Recalculating joint properties...\n")

        self.assistantButtonYes.hide()
        self.assistantButtonNo.hide()

        self.assistantStatus.setText(
            "<b>Step 5 of 6</b><br><br>"
            "⏳ Recalculating joint properties..."
        )

        QtWidgets.QApplication.processEvents()

        # Re-run joint detection
        self.showJointProperties()

    def finalizeAssistant(self):
        """Step 6: Finalize and prepare for simulation"""

        App.Console.PrintMessage("\n Finalizing Assistant \n")

        # Generate DAP3D input file content


        inBodies_content = self.generateInBodies()
        inJoints_content = self.generateInJoints()
        inPoints_content = self.generateInPoints()
        inVectors_content = self.generateInVectors()
        inForces_content = self.generateInForces()

        # Display summary to user


        mass_str = f"{self.bodyMass:.6e}" if hasattr(self, 'bodyMass') and self.bodyMass else "Unknown"

        self.assistantStep(
            6,
            6,
            "✅ Simulation Ready!",
            f"""
            <b>✅ Assembly setup complete!</b><br><br>

            All parameters have been confirmed:<br>
            • ✅ Body detected<br>
            • ✅ Center of Mass confirmed<br>
            • ✅ Mass and Inertia confirmed<br>
            • ✅ Joint axis confirmed<br><br>

            <b>Summary:</b><br>
            • Moving Body: {self.movingBody.Label if self.movingBody else 'Unknown'}<br>
            • Mass: {mass_str} kg<br>
            • Joint Type: {self.jointParams.get('joint_type', 'Unknown')}<br><br>

            <b>DAP3D Input Files Generated:</b><br>
            • ✓ inBodies.m<br>
            • ✓ inJoints.m<br>
            • ✓ inPoints.m<br>
            • ✓ inVectors.m<br>
            • ✓ inForces.m<br><br>

            Press <b>"Run Kinematics"</b> to run the simulation.
            """
        )

        # Store generated content for later use


        self.dap3dInputs = {
            'inBodies': inBodies_content,
            'inJoints': inJoints_content,
            'inPoints': inPoints_content,
            'inVectors': inVectors_content,
            'inForces': inForces_content,
            'inVectors2': self.generateInVectors2(),
            'inFuncts': self.generateInFuncts(),
            'inAnimate': self.generateInAnimate(),
        }

        # Enable Run button

        try:
            self.form.RunKinematicsButton.setEnabled(True)
            self.form.RunKinematicsButton.setVisible(True)
            self.form.RunKinematicsButton.setToolTip("Run kinematics simulation")
        except Exception as e:
            App.Console.PrintError(f"[Finalize] Could not show RunKinematicsButton: {e}\n")

        if hasattr(self, "highlightAxisButton"):
            self.highlightAxisButton.setVisible(False)
        if hasattr(self, "RecheckButton"):
            self.RecheckButton.setVisible(False)

        # Button to write the .m files to the DAP3D Models folder


        if not hasattr(self, 'exportDap3dButton'):
            self.exportDap3dButton = QtWidgets.QPushButton("💾 Export DAP3D Model Files")
            self.exportDap3dButton.clicked.connect(self.exportDap3dModel)
            self.assistantLayout.addWidget(self.exportDap3dButton)
        self.exportDap3dButton.show()
        if hasattr(self, 'exportCsvButton'):
            self.exportCsvButton.show()
        self.swingWidget.show()
        QtWidgets.QApplication.processEvents()
        if hasattr(self.form, "scrollArea"):
            scrollbar = self.form.scrollArea.verticalScrollBar()
            scrollbar.setValue(scrollbar.maximum())

    # DAP3D input-file generation
    #
    # Single moving body, one revolute joint to ground, gravity only.
    # Uses data stored by showInitialBodyState (bodyR, bodyP, bodyR3x3,
    # bodyCOM_mm), showMassProperties (bodyMass, bodyJp) and
    # showJointProperties (jointParams).

    def generateInBodies(self):
        mass = getattr(self, "bodyMass", None) or 1.0
        Jp = getattr(self, "bodyJp", None) or [[1, 0, 0], [0, 1, 0], [0, 0, 1]]
        r = getattr(self, "bodyR", [0.0, 0.0, 0.0])
        p = getattr(self, "bodyP", [1.0, 0.0, 0.0, 0.0])

        rdot, wv = [0.0, 0.0, 0.0], [0.0, 0.0, 0.0]
        try:
            _d = self._buildSwingModel()[0]
            if abs(_d.omega) > 0.0:
                wv = [_d.omega * x for x in _d.a]               # global angular velocity
                rdot = [_d.omega * x for x in _d.a_x_r0]        # CoM velocity = w x (com - pivot)
        except Exception:
            pass
        lines = [
            "function inBodies",
            "include_global",
            "Body = Body_struct;",
            "",
            "B1 = Body;",
            f"B1.mass = {mass:.9e};",
            "B1.Jp = [{:.9e} {:.9e} {:.9e}\n"
            "         {:.9e} {:.9e} {:.9e}\n"
            "         {:.9e} {:.9e} {:.9e}];".format(
                Jp[0][0], Jp[0][1], Jp[0][2],
                Jp[1][0], Jp[1][1], Jp[1][2],
                Jp[2][0], Jp[2][1], Jp[2][2],
            ),
            f"B1.r = [{r[0]:.9e};{r[1]:.9e};{r[2]:.9e}];",
            f"B1.p = [{p[0]:.9e};{p[1]:.9e};{p[2]:.9e};{p[3]:.9e}];",
            "B1.r_dot = [{:.9e};{:.9e};{:.9e}];".format(*rdot),
            "B1.w = [{:.9e};{:.9e};{:.9e}];".format(*wv),
            "",
            "% DAP3D never sets J_inv itself (Inertia_Matrix.m has that line commented out),",
            "% so it would stay eye(3) = an inertia of 1 kg m^2. Set it here. For a single",
            "% fixed axis the axis-axis entry of inv(J) does not change with the rotation.",
            "B1.J_inv = inv(B1.Jp);",
            "",
            "Bodies = [B1];",
        ]
        return "\n".join(lines) + "\n"

    def _dap3dDamper(self):
        try:
            if self.swingDampSpin.value() <= 0.0:
                return None
            dyn, axis, pivot, com, mass, I_axis = self._buildSwingModel()
        except Exception:
            return None
        if dyn.arm < 1e-6:
            return None
        a, gh = dyn.a, dyn.gh
        ag = sum(a[i] * gh[i] for i in range(3))
        e = [gh[i] - a[i] * ag for i in range(3)]
        en = math.sqrt(sum(x * x for x in e))
        if en < 1e-9:
            return None
        e = [x / en for x in e]                                   # hanging direction
        t = [a[1] * e[2] - a[2] * e[1], a[2] * e[0] - a[0] * e[2], a[0] * e[1] - a[1] * e[0]]
        d = dyn.arm
        pv = (pivot.x / 1000.0, pivot.y / 1000.0, pivot.z / 1000.0)
        anchor = [pv[i] + d * e[i] + 20.0 * d * t[i] for i in range(3)]
        return dyn.c / d ** 2, anchor

    def generateInPoints(self):
        jp = getattr(self, "jointParams", {}) or {}
        pos = jp.get("position", App.Vector(0, 0, 0))
        com = getattr(self, "bodyCOM_mm", App.Vector(0, 0, 0))
        R = getattr(self, "bodyR3x3", [[1, 0, 0], [0, 1, 0], [0, 0, 1]])

        # Vector from CoM to the joint point, in mm, global axes -> metres
        delta_m = [
            (pos.x - com.x) / 1000.0,
            (pos.y - com.y) / 1000.0,
            (pos.z - com.z) / 1000.0,
        ]
        # Rotate into the body-fixed frame: local = R^T * global
        local = self._mat3_vec(self._mat3_transpose(R), delta_m)

        # Ground point: ground frame == global frame, so no rotation needed
        pj_m = [pos.x / 1000.0, pos.y / 1000.0, pos.z / 1000.0]

        lines = [
            "function inPoints",
            "include_global",
            "Point = Point_struct;",
            "",
            "P1 = Point;",
            "P1.Bindex = 1;",
            f"P1.sPp = [{local[0]:.9e};{local[1]:.9e};{local[2]:.9e}];",
            "",
            "P2 = Point;",
            "P2.Bindex = 0;",
            f"P2.sPp = [{pj_m[0]:.9e};{pj_m[1]:.9e};{pj_m[2]:.9e}];",
            "",
            "Points = [P1; P2];",
        ]
        dmp = self._dap3dDamper()
        if dmp is not None:
            anc = dmp[1]
            lines[-1:] = [
                "",
                "% damper: CoM (body origin) and a far ground anchor",
                "P3 = Point;",
                "P3.Bindex = 1;",
                "P3.sPp = [0;0;0];",
                "",
                "P4 = Point;",
                "P4.Bindex = 0;",
                f"P4.sPp = [{anc[0]:.9e};{anc[1]:.9e};{anc[2]:.9e}];",
                "",
                "Points = [P1; P2; P3; P4];",
            ]
        return "\n".join(lines) + "\n"

    def generateInVectors(self):
        jp = getattr(self, "jointParams", {}) or {}
        axis = jp.get("axis", App.Vector(0, 0, 1))
        axis_n = self._canonicalAxis(axis)
        R = getattr(self, "bodyR3x3", [[1, 0, 0], [0, 1, 0], [0, 0, 1]])
        axis_local = self._mat3_vec(self._mat3_transpose(R), [axis_n.x, axis_n.y, axis_n.z])

        # DAP3D's normal_vectors.m reads the global variable "Vectors1",
        # not "Vectors".
        lines = [
            "function inVectors1",
            "include_global",
            "Vector = Vector1_struct;",
            "",
            "V1 = Vector;",
            "V1.Bindex = 1;",
            f"V1.sp = [{axis_local[0]:.9e};{axis_local[1]:.9e};{axis_local[2]:.9e}];",
            "",
            "V2 = Vector;",
            "V2.Bindex = 0;",
            f"V2.sp = [{axis_n.x:.9e};{axis_n.y:.9e};{axis_n.z:.9e}];",
            "",
            "Vectors1 = [V1; V2];",
        ]
        return "\n".join(lines) + "\n"

    def generateInJoints(self):
        lines = [
            "function inJoints",
            "include_global",
            "Joint = Joint_struct;",
            "",
            "J1 = Joint;",
            "J1.type = 'rev';",
            "J1.iPindex = 1;",
            "J1.jPindex = 2;",
            "J1.iVindex_a = 1;",
            "J1.jVindex_a = 2;",
            "",
            "Joints = [J1];",
        ]
        return "\n".join(lines) + "\n"

    def generateInForces(self):
        g = getattr(self, "gravity_vector", App.Vector(0, 0, -1))
        try:
            gn = g.normalize()
        except Exception:
            gn = g

        lines = [
            "function inForces",
            "include_global",
            "Force = Force_struct;",
            "",
            "S1 = Force;",
            "S1.type = 'weight';",
            "S1.gravity = 9.81;",
            f"S1.wgt = [{gn.x:.6f};{gn.y:.6f};{gn.z:.6f}];",
            "",
            "Forces = [S1];",
        ]
        dmp = self._dap3dDamper()
        if dmp is not None:
            lines[-1:] = [
                "",
                "S2 = Force;",
                "S2.type = 'ptp';",
                "S2.V2index = 1;",
                "S2.k = 0;",
                "S2.el_0 = 0;",
                f"S2.c = {dmp[0]:.9e};   % N s/m  (= c_rot / d^2)",
                "S2.f_a = 0;",
                "",
                "Forces = [S1; S2];",
            ]
        return "\n".join(lines) + "\n"

    def generateInVectors2(self):
        if self._dap3dDamper() is not None:
            return (
                "function inVectors2\n"
                "include_global\n"
                "Vector = Vector2_struct;\n"
                "\n"
                "V1 = Vector;\n"
                "V1.iPindex = 3;   % tail: CoM on the body\n"
                "V1.jPindex = 4;   % head: ground anchor (ground point must be j)\n"
                "\n"
                "Vectors2 = [V1];\n"
            )
        # No body-to-body vectors needed for a single-body pendulum.
        return (
            "function inVectors2\n"
            "include_global\n"
            "Vector = Vector2_struct;\n"
            "\n"
            "Vectors2 = [];\n"
        )

    def generateInFuncts(self):
        # No driver functions used (gravity drives the motion).
        return (
            "function inFuncts\n"
            "include_global\n"
            "Funct = Funct_struct;\n"
            "\n"
            "Functs = [];\n"
        )
    def generateInAnimate(self):
        body = self.movingBody
        com = getattr(self, "bodyCOM_mm", App.Vector(0, 0, 0))
        R = getattr(self, "bodyR3x3", [[1, 0, 0], [0, 1, 0], [0, 0, 1]])
        Rt = self._mat3_transpose(R)

        vertices = body.Shape.Vertexes

        # Draw the pendulum as a straight rod: DAP3D draws lines from the body
        # origin (= CoM) to every animation point, so two points give
        # pivot CoM tip. The tip is the far end of the body measured along
        # the pivot->CoM direction.
        jp0 = getattr(self, "jointParams", {}) or {}
        pv0 = jp0.get("position", getattr(self, "currentOrigin", App.Vector(0, 0, 0)))
        u = App.Vector(com.x - pv0.x, com.y - pv0.y, com.z - pv0.z)
        if u.Length < 1e-9:
            u = App.Vector(0, 0, -1)
        u.normalize()
        L = max(((v.X - pv0.x) * u.x + (v.Y - pv0.y) * u.y + (v.Z - pv0.z) * u.z) for v in vertices)
        tip = App.Vector(pv0.x + L * u.x, pv0.y + L * u.y, pv0.z + L * u.z)

        point_lines = []
        for i, q in enumerate((pv0, tip)):
            delta_m = [(q.x - com.x) / 1000.0, (q.y - com.y) / 1000.0, (q.z - com.z) / 1000.0]
            local = self._mat3_vec(Rt, delta_m)
            point_lines.append(
                f"P{i+1} = Point; P{i+1}.Bindex = 1; "
                f"P{i+1}.sPp = [{local[0]:.6e};{local[1]:.6e};{local[2]:.6e}];"
            )

        # Semicolon-joined (column vector): initialize.m concatenates
        # Points = [Points; Points_anim] vertically.
        points_list = "; ".join(f"P{i+1}" for i in range(len(point_lines)))

        # Zoom the animation window to the pendulum: a cube centred on the pivot,
        # sized to the farthest vertex (so the swing fills the plot).
        jp_ = getattr(self, "jointParams", {}) or {}
        pv = jp_.get("position", getattr(self, "currentOrigin", App.Vector(0, 0, 0)))
        reach = 0.0
        for v in vertices:
            reach = max(reach, math.sqrt((v.X - pv.x) ** 2 + (v.Y - pv.y) ** 2 + (v.Z - pv.z) ** 2))
        reach = max(reach / 1000.0 * 1.25, 0.02)
        cx, cy, cz = pv.x / 1000.0, pv.y / 1000.0, pv.z / 1000.0
        lim = (cx - reach, cx + reach, cy - reach, cy + reach, cz - reach, cz + reach)

        lines = [
            "function inAnimate",
            "include_global",
            "Point = Point_struct;",
            "",
            *point_lines,
            "",
            f"Points_anim = [{points_list}];",
            "",
            f"xmin={lim[0]:.4f}; xmax={lim[1]:.4f}; ymin={lim[2]:.4f}; ymax={lim[3]:.4f}; zmin={lim[4]:.4f}; zmax={lim[5]:.4f};",
            "AZ = 0; EL = 0;   % side view (looking along +y). Use AZ=60; EL=20 for a 3-D view",
        ]
        return "\n".join(lines) + "\n"

    def writeDap3dModel(self, folder_path, model_name="FreeCADModel"):
        """
        Write the generated .m files into <folder_path>/<model_name>/.
        folder_path should be the DAP3D 'Models' directory (or any writable folder
        you will point MATLAB's 'addpath'/model prompt at).
        Returns the full model folder path.
        """
        import os

        model_dir = os.path.join(folder_path, model_name)
        os.makedirs(model_dir, exist_ok=True)

        files = {
            "inBodies.m": self.generateInBodies(),
            "inPoints.m": self.generateInPoints(),
            "inVectors1.m": self.generateInVectors(),
            "inVectors2.m": self.generateInVectors2(),
            "inJoints.m": self.generateInJoints(),
            "inForces.m": self.generateInForces(),
            "inFuncts.m": self.generateInFuncts(),
            "inAnimate.m": self.generateInAnimate(),
        }

        for filename, content in files.items():
            with open(os.path.join(model_dir, filename), "w", encoding="utf-8", newline="\n") as f:
                f.write(content)

        App.Console.PrintMessage(f"[DAP3D export] Wrote model files to: {model_dir}\n")
        try:
            self._writeDap3dRunHelpers(model_dir)
        except Exception as e:
            App.Console.PrintWarning(f"[DAP3D export] Could not write run helpers: {e}\n")
        return model_dir

    def _writeDap3dRunHelpers(self, model_dir):
        """Self-check + run instructions + a MATLAB script that turns the DAP3D
        result (T, uT) into the angle-from-hanging curve."""
        import math
        jp = getattr(self, "jointParams", {}) or {}
        pos = jp.get("position", self.currentOrigin)
        com = self.bodyCOM_mm
        R = self.bodyR3x3
        r = self.bodyR

        # 1) Does the exported model satisfy the pin constraint at t = 0?
        delta = [(pos.x - com.x) / 1000.0, (pos.y - com.y) / 1000.0, (pos.z - com.z) / 1000.0]
        local = self._mat3_vec(self._mat3_transpose(R), delta)
        glob = self._mat3_vec(R, local)
        res = [r[i] + glob[i] - (pos.x, pos.y, pos.z)[i] / 1000.0 for i in range(3)]
        res_norm = math.sqrt(sum(x * x for x in res))
        App.Console.PrintMessage(
            "[DAP3D check] pin residual at t=0 = %.3e m (must be ~0); "
            "pivot-to-CoM distance = %.4f m\n" % (
                res_norm, math.sqrt(sum(x * x for x in delta))))
        if res_norm > 1e-6:
            App.Console.PrintWarning("[DAP3D check] pin residual is NOT zero - the model is inconsistent!\n")

        # 2) Expected behaviour from the same physics used in the FreeCAD swing
        T = None
        info = ""
        try:
            dyn, axis, pivot, comv, mass, I_axis = self._buildSwingModel()
            T = dyn.small_angle_period()
            ang0 = self._hangingAngle(pivot, axis, comv)
            info = ("mass = %.6g kg, I about CoM (axis) = %.6g kg m^2, pivot-CoM arm = %.4f m\n"
                    "start angle from hanging = %s deg\n"
                    "small-angle period = %s s\n" % (
                        mass, I_axis, dyn.arm,
                        ("%.2f" % ang0) if ang0 is not None else "n/a",
                        ("%.4f" % T) if T else "n/a"))
        except Exception as e:
            info = f"(could not compute expected values: {e})\n"
        tfinal = (3.0 * T) if T else 5.0
        try:
            if dyn.c > 0:
                # run until the amplitude has decayed to 0.1 % (ln 1000 time constants 2 Ip / c)
                tfinal = max(tfinal, math.log(1000.0) * 2.0 * dyn.Ip / dyn.c)
        except Exception:
            pass
        dt = (T / 100.0) if T else 0.02
        dt = float("%.2g" % dt)

        txt = f"""HOW TO RUN THIS MODEL IN DAP3D

{info}
1. In MATLAB: cd to the DAP3D folder, run   dap
2. Folder name .............. {os.path.basename(model_dir)}
3. Correct initial conditions? ... y
4. Redundancy must be 0.
5. Final time ............... {tfinal:.3g}   (about 3 periods; 0 = static check only)
6. Reporting time-step ...... {dt:g}
7. Standard or Penalty ...... s
8. Then run   animate   (stick drawing: lines go from the body ORIGIN = its
   centre of mass, to every drawn point, so all lines meet at the CoM marker r1)
9. Then run   post   and finally   dap_plot_angle   (in this folder)
   to plot the angle from hanging against time. It must oscillate with the
   period above (a bit longer for large start angles) and keep its amplitude
   if there is no damping.

Damping: the rotational damping typed in the assistant ({self.swingDampSpin.value():g} N m s/rad)
is modelled in DAP3D by a point-to-point damper (DAP3D has no rotational damper).
It matches the check script exactly at the bottom of the swing and is a few percent
weaker at large angles (factor cos^2 of the angle from hanging), so the decay
rates agree closely but not to the last digit. Set the damping BEFORE exporting.

If nothing moves: the start angle is 0 (hanging). Set a tilt in the assistant.
"""
        with open(os.path.join(model_dir, "RUN_ME.txt"), "w", encoding="utf-8") as f:
            f.write(txt)

        a = self._canonicalAxis(self.currentAxis)
        g = App.Vector(self.gravity_vector)
        g.normalize()
        pv = App.Vector(pos.x, pos.y, pos.z)
        m = f"""% dap_plot_angle.m - run AFTER dap (T, uT in the workspace).
% Angle of the centre of mass from the hanging position, right-hand rule
% about the joint axis (same definition as the FreeCAD assistant).
a  = [{a.x:.12g} {a.y:.12g} {a.z:.12g}];      % joint axis
gh = [{g.x:.12g} {g.y:.12g} {g.z:.12g}];      % gravity direction
pv = [{pv.x/1000:.12g} {pv.y/1000:.12g} {pv.z/1000:.12g}];   % pivot [m]
r  = uT(:,1:3);                                % body origin = CoM [m]
rel = r - pv;
rp  = rel - (rel*a')*a;                        % remove component along the axis
e   = gh - (gh*a')*a;  e = e/norm(e);          % hanging direction
ang = zeros(size(T));
for k = 1:numel(T)
    v = rp(k,:);
    ang(k) = atan2d(dot(a, cross(e, v)), dot(e, v));
end
figure; plot(T, ang, 'LineWidth', 1.5); grid on;
xlabel('time [s]'); ylabel('angle from hanging [deg]');
title('DAP3D result: pendulum angle');
fprintf('pivot-to-CoM distance at the end = %.6f m (must stay constant)\\n', norm(rp(end,:)));
fprintf('pivot-to-CoM distance at start   = %.6f m\\n', norm(rp(1,:)));

% diagnostics: what did DAP3D actually load?
Texp = {T if T else 0:.12g};       % expected small-angle period [s] from FreeCAD
Dexp = {self.swingDampSpin.value():.12g};      % damping set in FreeCAD [N m s/rad]
y0 = ang - mean(ang);
zc = find(y0(1:end-1).*y0(2:end) < 0);
if numel(zc) >= 3
    tz = T(zc) - y0(zc).*(T(zc+1)-T(zc))./(y0(zc+1)-y0(zc));
    fprintf('measured period = %.4f s   (FreeCAD expects about %.4f s)\\n', 2*mean(diff(tz)), Texp);
else
    fprintf('fewer than 2 half-swings in the run: use a longer final time\\n');
end
fprintf('amplitude first / last peak = %.2f / %.2f deg  (damping set: %g)\\n', ...
        max(abs(ang(1:ceil(end/10)))), max(abs(ang(floor(0.9*end):end))), Dexp);
global Bodies Points Forces
try
    fprintf('B1.mass = %g kg\\n', Bodies(1).mass);
    fprintf('B1.Jp diagonal = %g %g %g kg m^2\\n', diag(Bodies(1).Jp));
    fprintf('B1.J_inv diagonal = %g %g %g  (must be about 1/Jp, NOT 1 1 1)\\n', diag(Bodies(1).J_inv));
    fprintf('pin point on the body (body axes) = [%g %g %g], distance from CoM = %g m\\n', ...
            Points(1).sPp, norm(Points(1).sPp));
    fprintf('force elements loaded = %d  (2 = weight + damper)\\n', numel(Forces));
    for k = 1:numel(Forces)
        fprintf('  force %d: type %s, c = %g, k = %g, gravity = %g, wgt = [%g %g %g]\\n', ...
            k, Forces(k).type, Forces(k).c, Forces(k).k, Forces(k).gravity, Forces(k).wgt);
    end
catch err
    disp(['(model globals not readable: ' err.message ')']);
end
"""
        with open(os.path.join(model_dir, "dap_plot_angle.m"), "w", encoding="utf-8") as f:
            f.write(m)

    def exportDap3dModel(self):
        """Prompt for the DAP3D Models folder and write the input files into it."""
        folder = QtWidgets.QFileDialog.getExistingDirectory(
            self.form, "Select the DAP3D 'Models' folder"
        )
        if not folder:
            return None

        name = self.movingBody.Label if getattr(self, "movingBody", None) else "FreeCADModel"
        # Keep it a valid MATLAB folder/function-safe name (letters, numbers, underscore)
        import re
        safe_name = re.sub(r"[^A-Za-z0-9_]", "_", name)
        if not safe_name or not safe_name[0].isalpha():
            safe_name = "M_" + safe_name

        return self.writeDap3dModel(folder, safe_name)

    def get_target_body(self):
        """Retrieves and validates the current active moving body."""
        # Priority 1: Use assigned class attribute if it exists and is valid
        if hasattr(self, 'movingBody') and self.movingBody is not None:
            return self.movingBody

        # Priority 2: Fall back to active document selection if user clicked a body
        selection = Gui.Selection.getSelection()
        if selection:
            for obj in selection:
                if hasattr(obj, 'Shape') and obj.Shape.Volume > 0:
                    return obj

        # Priority 3: Fall back to the first Part/Body in the active document
        doc = App.ActiveDocument
        if doc:
            for obj in doc.Objects:
                if obj.isDerivedFrom("App::Part") or obj.isDerivedFrom("PartDesign::Body"):
                    return obj

        return None

    def export_simulation_calculations_to_csv(self):
        """Exports assembly parameters and physical calculation logs to a CSV file matching the required sectioned layout."""
        try:
            import openpyxl  # noqa: F401
            have_xlsx = True
        except Exception:
            have_xlsx = False
        file_path, sel = QtWidgets.QFileDialog.getSaveFileName(
            None,
            "Save Calculation Results",
            self._defaultCsvName(".xlsx" if have_xlsx else ".csv"),
            "Excel workbook (*.xlsx);;CSV Files (*.csv)" if have_xlsx else "CSV Files (*.csv)"
        )

        if not file_path:
            return
        if not file_path.lower().endswith((".xlsx", ".csv")):
            file_path += ".xlsx" if (have_xlsx and "xlsx" in str(sel)) else ".csv"
        if file_path.lower().endswith(".xlsx") and not have_xlsx:
            file_path = file_path[:-5] + ".csv"

        # Common engineering materials: (name, density in kg/m^3).
        # Used ONLY as a fallback to name a material from its density when FreeCAD
        # gives us a density but no material name.
        KNOWN_MATERIALS = [
            ("Magnesium", 1740), ("Aluminium", 2700), ("Titanium", 4500),
            ("Zinc", 7140), ("Cast Iron", 7200), ("Steel", 7850),
            ("Stainless Steel", 8000), ("Brass", 8500), ("Nickel", 8900),
            ("Copper", 8960), ("Lead", 11340),
            ("ABS Plastic", 1050), ("PLA Plastic", 1240), ("Nylon", 1150),
            ("Polycarbonate", 1200), ("Acrylic (PMMA)", 1180),
        ]

        def guess_material_from_density(density_kg_mm3, tolerance=0.03):
            """Returns 'Name (estimated from density)' or None if nothing is within tolerance."""
            if density_kg_mm3 is None:
                return None
            d = density_kg_mm3 * 1e9  # kg/mm^3 -> kg/m^3
            best = min(KNOWN_MATERIALS, key=lambda m: abs(m[1] - d))
            if abs(best[1] - d) / best[1] <= tolerance:
                return f"{best[0]} (estimated from density)"
            return None

        def density_to_kg_mm3(val):
            """Convert any FreeCAD density representation to kg/mm^3."""
            if val is None:
                return None
            # FreeCAD Quantity object (has getValueAs)
            if hasattr(val, "getValueAs"):
                try:
                    return val.getValueAs("kg/m^3") / 1e9
                except Exception:
                    pass
            # String such as '7900 kg/m^3'
            if isinstance(val, str):
                try:
                    return App.Units.Quantity(val).getValueAs("kg/m^3") / 1e9
                except Exception:
                    try:
                        num = float(val.split()[0])
                        return num / 1e9 if num > 1.0 else num
                    except Exception:
                        return None
            # Bare number (no unit info): assume kg/m^3 if large, else already kg/mm^3
            if isinstance(val, (int, float)):
                return val / 1e9 if val > 1.0 else val
            return None

        def find_material_holders(obj):
            """The object itself, its linked object, and any child solids (for App::Part / Body)."""
            holders = [obj]
            try:
                linked = obj.getLinkedObject(True)
                if linked is not None and linked not in holders:
                    holders.append(linked)
            except Exception:
                pass
            for parent in list(holders):
                for child in getattr(parent, "Group", []) or []:
                    if child not in holders:
                        holders.append(child)
                tip = getattr(parent, "Tip", None)
                if tip is not None and tip not in holders:
                    holders.append(tip)
            return holders

        def get_exact_material_and_density(obj):
            """Returns (material name, density in kg/mm^3). Prints diagnostics to the FreeCAD console."""
            if obj is None:
                return "Not Defined", None

            mat_name = None
            density = None
            App.Console.PrintMessage(f"[CSV material] Looking up material for '{obj.Label}' ({obj.TypeId})\n")

            # Strategy 0: ShapeMaterial (FreeCAD 1.0+), on the object, its link, or its children
            for holder in find_material_holders(obj):
                if not hasattr(holder, "ShapeMaterial"):
                    continue
                try:
                    sm = holder.ShapeMaterial
                    if sm is None:
                        continue
                    App.Console.PrintMessage(
                        f"[CSV material]   ShapeMaterial found on '{holder.Label}' ({holder.TypeId}); "
                        f"Name={getattr(sm, 'Name', None)!r}\n"
                    )
                    raw = None
                    try:
                        raw = sm.getPhysicalValue("Density")
                    except Exception:
                        pass
                    if raw is None:
                        raw = getattr(sm, "Properties", {}).get("Density")
                    App.Console.PrintMessage(f"[CSV material]   raw Density = {raw!r} ({type(raw).__name__})\n")
                    d = density_to_kg_mm3(raw)
                    name = getattr(sm, "Name", None) or getattr(sm, "Label", None)
                    if d is not None:
                        density, mat_name = d, name
                        break
                    if name and not mat_name:
                        mat_name = name
                except Exception as e:
                    App.Console.PrintError(f"[CSV material]   ShapeMaterial read failed on '{holder.Label}': {e}\n")

            # Strategy 1: legacy dict-style Material property (older FreeCAD / FEM cards)
            if density is None:
                for holder in find_material_holders(obj):
                    card = getattr(holder, "Material", None)
                    if isinstance(card, dict) and card.get("Density") is not None:
                        density = density_to_kg_mm3(card.get("Density"))
                        mat_name = card.get("Name") or card.get("CardName") or mat_name
                        break

            # Strategy 2: no material name found -> infer it from the density
            if density is not None and (not mat_name or mat_name in ("Not Defined", "Defined Material")):
                guessed = guess_material_from_density(density)
                if guessed:
                    mat_name = guessed

            if density is None:
                App.Console.PrintWarning(
                    f"[CSV material] No density found for '{obj.Label}'. "
                    "Assign a material to the body (Part > Material) or check the console lines above.\n"
                )
            return mat_name if mat_name else "Not Defined", density

        # 1. Safely retrieve assembly bodies and properties
        moving_body = self.get_target_body()
        if moving_body is None:
            App.Console.PrintError("Error: No valid body found or selected in the model!\n")
            return

        fixed_body = getattr(self, 'groundedBody', None)

        # Retrieve system properties for moving body
        moving_mat_name, moving_density = get_exact_material_and_density(moving_body)
        moving_vol = moving_body.Shape.Volume if hasattr(moving_body, "Shape") else "N/A"

        if isinstance(moving_vol, (int, float)) and moving_density is not None:
            moving_mass = moving_vol * moving_density
        else:
            moving_mass = "N/A"

        # Retrieve system properties for fixed body
        fixed_mat_name = "N/A"
        fixed_vol = "N/A"
        _fixed_density_val = None

        if fixed_body:
            fixed_mat_name, _fixed_density_val = get_exact_material_and_density(fixed_body)
            if hasattr(fixed_body, "Shape"):
                fixed_vol = fixed_body.Shape.Volume

        # Materials assigned in Setup 3 take priority over auto-detection
        _bm = getattr(self, "_bodyMaterials", {}) or {}
        if moving_body.Name in _bm and _bm[moving_body.Name][0] is not None:
            moving_density = _bm[moving_body.Name][0]
            moving_mat_name = _bm[moving_body.Name][1] or moving_mat_name
            if isinstance(moving_vol, (int, float)):
                moving_mass = moving_vol * moving_density
        fixed_density = "N/A"
        fixed_mass = "N/A"
        if fixed_body:
            if fixed_body.Name in _bm and _bm[fixed_body.Name][0] is not None:
                fixed_density = _bm[fixed_body.Name][0]
                fixed_mat_name = _bm[fixed_body.Name][1] or fixed_mat_name
            elif _fixed_density_val is not None:
                fixed_density = _fixed_density_val
            if fixed_density != "N/A" and isinstance(fixed_vol, (int, float)):
                fixed_mass = fixed_vol * fixed_density

        # Extract kinematics: Centre of mass & Euler parameters (Quaternion)
        moving_shape = moving_body.Shape
        moving_com = moving_shape.CenterOfMass
        moving_q = moving_body.Placement.Rotation.Q

        if fixed_body and hasattr(fixed_body, "Shape"):
            fixed_com = fixed_body.Shape.CenterOfMass
            fixed_q = fixed_body.Placement.Rotation.Q
        else:
            fixed_com = None
            fixed_q = None

        # Joint info gathered during Step 5 (Joint Properties)
        joint_params = getattr(self, 'jointParams', {}) or {}
        joint_obj = joint_params.get('joint')
        joint_name = getattr(joint_obj, 'Label', None) or "N/A"
        joint_type_display = str(joint_params.get('joint_type', 'N/A')).lower()

        # Driving axis & its origin, captured during Step 1 (Highlight Driving Axis)
        axis_vec = getattr(self, 'currentAxis', None) or App.Vector(0, 0, 0)
        origin_vec = getattr(self, 'currentOrigin', None) or App.Vector(0, 0, 0)

        # Dominant axis letter (X/Y/Z) for the "axis of rotation" column
        axis_components = {"X": abs(axis_vec.x), "Y": abs(axis_vec.y), "Z": abs(axis_vec.z)}
        axis_letter = max(axis_components, key=axis_components.get)

        # Assembly / document name
        try:
            assembly_name = App.ActiveDocument.Label if App.ActiveDocument else "Unnamed"
        except Exception:
            assembly_name = "Unnamed"

        # 2. Write Data to CSV
        import datetime

        def num(v, tol=1e-12, sig=8):
            """Clean number for a CSV cell: no float noise, no -0.0."""
            try:
                v = float(v)
            except (TypeError, ValueError):
                return v
            if abs(v) < tol:
                return 0.0
            return float(f"{v:.{sig}g}")

        def com_row(label, state, com, q):
            return [
                label, state,
                num(com.x, 1e-4), num(com.y, 1e-4), num(com.z, 1e-4),
                num(q[3], 1e-9), num(q[0], 1e-9), num(q[1], 1e-9), num(q[2], 1e-9),
            ]

        # Setup values
        g_vec = App.Vector(getattr(self, "gravity_vector", App.Vector(0, 0, -1)))
        if g_vec.Length < 1e-12:
            g_vec = App.Vector(0, 0, -1)
        g_vec.normalize()
        try:
            tilt_deg = self._hangingAngle(origin_vec, axis_vec, moving_com)
        except Exception:
            tilt_deg = None

        axis_c = self._canonicalAxis(axis_vec)  # same sign convention as the DAP3D export
        axis_letter = max(
            {"X": abs(axis_c.x), "Y": abs(axis_c.y), "Z": abs(axis_c.z)}.items(),
            key=lambda kv: kv[1],
        )[0]

        try:
            file_path = self._writablePath(file_path)
            if not file_path:
                return
            # utf-8-sig + a "sep=," first line make Excel split the columns into
            # separate cells whatever the regional list separator is (e.g. South
            # Africa / Europe use ';', which otherwise puts each row in one cell).
            import contextlib
            rows = []

            class _RowSink:
                def writerow(self_, r):
                    rows.append(list(r))

            with contextlib.nullcontext():
                w = _RowSink()

                def section(title):
                    w.writerow([title])

                def blank():
                    w.writerow([])

                # 1. Title block
                w.writerow(["SIMULATION DATA EXPORT"])
                w.writerow(["Assembly name", assembly_name])
                w.writerow(["Exported on", datetime.datetime.now().strftime("%Y-%m-%d %H:%M")])
                blank()

                # 1. Setup
                section("1. SETUP")
                w.writerow(["Gravity X", "Gravity Y", "Gravity Z", "g (m/s^2)"])
                w.writerow([
                    num(g_vec.x, 1e-9), num(g_vec.y, 1e-9), num(g_vec.z, 1e-9), 9.81,
                ])
                blank()

                # 2. Initial conditions of the pendulum
                section("2. INITIAL CONDITIONS")
                w.writerow(["Tilt angle from hanging (deg)", "Initial angular velocity (rad/s)",
                            "Damping coefficient (N*m*s/rad)", "Run time (s)", "Record step (s)"])
                w.writerow([
                    num(tilt_deg, 1e-9, 6) if tilt_deg is not None else "N/A",
                    num(self.swingOmegaSpin.value(), 1e-12, 6),
                    num(self.swingDampSpin.value(), 1e-12, 6),
                    num(self.swingTimeSpin.value(), 1e-12, 6),
                    num(self.swingRecSpin.value(), 1e-12, 6),
                ])
                blank()

                # 3. Bodies
                section("3. BODIES")
                w.writerow(["Body", "State", "Material", "Density (kg/mm^3)",
                            "Volume (mm^3)", "Mass (kg)"])
                if fixed_body:
                    w.writerow([
                        fixed_body.Label, "fixed", fixed_mat_name,
                        num(fixed_density) if fixed_density != "N/A" else "N/A",
                        num(fixed_vol, 1e-9) if fixed_vol != "N/A" else "N/A",
                        num(fixed_mass) if fixed_mass != "N/A" else "N/A",
                    ])
                w.writerow([
                    moving_body.Label, "moving", moving_mat_name,
                    num(moving_density) if moving_density is not None else "N/A",
                    num(moving_vol, 1e-9) if moving_vol != "N/A" else "N/A",
                    num(moving_mass) if moving_mass != "N/A" else "N/A",
                ])
                blank()

                # 4. Joint
                section("4. JOINT")
                w.writerow(["Joint", "Type", "Axis of rotation",
                            "Axis X", "Axis Y", "Axis Z",
                            "Location X (mm)", "Location Y (mm)", "Location Z (mm)"])
                w.writerow([
                    joint_name, joint_type_display, axis_letter,
                    num(axis_c.x, 1e-9), num(axis_c.y, 1e-9), num(axis_c.z, 1e-9),
                    num(origin_vec.x, 1e-4), num(origin_vec.y, 1e-4), num(origin_vec.z, 1e-4),
                ])
                blank()

                # 5. Kinematics
                section("5. KINEMATICS (INITIAL STATE)")
                w.writerow(["Body", "State",
                            "Centre of Mass X (mm)", "Centre of Mass Y (mm)", "Centre of Mass Z (mm)",
                            "Euler e0 (Scalar)", "Euler e1 (X)", "Euler e2 (Y)", "Euler e3 (Z)"])
                if fixed_body and fixed_com is not None and fixed_q is not None:
                    w.writerow(com_row(fixed_body.Label, "fixed", fixed_com, fixed_q))
                w.writerow(com_row(moving_body.Label, "moving", moving_com, moving_q))
                blank()

                # 6. Inertia
                jp = getattr(self, "bodyJp", None)
                section("6. INERTIA ABOUT CENTRE OF MASS (BODY AXES, kg*m^2)")
                w.writerow(["Body", "Jxx", "Jxy", "Jxz", "Jyy", "Jyz", "Jzz"])
                if jp:
                    w.writerow([
                        moving_body.Label,
                        num(jp[0][0]), num(jp[0][1]), num(jp[0][2]),
                        num(jp[1][1]), num(jp[1][2]), num(jp[2][2]),
                    ])
                else:
                    w.writerow([moving_body.Label] + ["N/A"] * 6)

            if file_path.lower().endswith(".xlsx"):
                self._writeExportWorkbook(file_path, rows)
                self._lastExportPath = file_path
            else:
                with open(file_path, mode='w', newline='', encoding='utf-8-sig') as f:
                    f.write("sep=,\r\n")
                    cw = csv.writer(f)
                    for r_ in rows:
                        cw.writerow(r_)
                    if self._haveSwingLog():
                        cw.writerow([])
                        cw.writerow(["7. SWING TRAJECTORY (FreeCAD, record step %.4g s)" % self._swingRecDt])
                        cw.writerow(self._trajHeads())
                        for r_ in self._swingLog:
                            cw.writerow(["%.10g" % v for v in r_])
                self._lastExportPath = None
            App.Console.PrintMessage(f"Calculations successfully exported to: {file_path}\n")
            if self._haveSwingLog():
                App.Console.PrintMessage("[Export] the recorded swing trajectory is included in this file.\n")
            else:
                App.Console.PrintMessage("[Export] run the swing to record its trajectory; it is then added to this workbook automatically.\n")

        except Exception as e:
            App.Console.PrintError(f"Failed to export calculations: {e}\n")

    def _defaultCsvName(self, ext=".csv"):
        """'<assembly name> simulation calculations<ext>' with illegal characters removed."""
        try:
            name = App.ActiveDocument.Label
        except Exception:
            name = ""
        name = re.sub(r'[\\/:*?"<>|]+', "", str(name)).strip()
        return f"{name} simulation calculations{ext}" if name else f"simulation calculations{ext}"

    def _writablePath(self, path):
        """Return a path that can really be written. If the chosen file is locked
        (typically still open in Excel) or in a protected folder, save next to it
        under a numbered name, then in the user's Documents folder, and tell the
        user. Returns None if nothing is writable."""
        def can_write(pth):
            try:
                with open(pth, "a"):
                    pass
                return True
            except OSError:
                return False

        if can_write(path):
            return path
        base, ext = os.path.splitext(path)
        folder = os.path.dirname(path)
        candidates = [f"{base} ({i}){ext}" for i in range(1, 10)]
        docs = os.path.join(os.path.expanduser("~"), "Documents")
        candidates += [os.path.join(docs, os.path.basename(f)) for f in candidates[:3]]
        for cand in candidates:
            if can_write(cand):
                msg = (f"'{os.path.basename(path)}' could not be written (it is probably "
                       f"open in Excel, or the folder is protected).\n\nSaved instead as:\n{cand}")
                App.Console.PrintWarning("[CSV] " + msg.replace("\n", " ") + "\n")
                try:
                    QtWidgets.QMessageBox.information(None, "CSV saved under a new name", msg)
                except Exception:
                    pass
                return cand
        App.Console.PrintError(f"[CSV] No writable location found for {path}\n")
        return None

    def recalculateMassProperties(self):

        App.Console.PrintMessage(
            "Recalculating mass properties...\n"
        )

        self.assistantButtonYes.hide()
        self.assistantButtonNo.hide()

        self.assistantStatus.setText(
            "<b>Step 4 of 6</b><br><br>"
            "⏳ Recalculating mass properties..."
        )

        QtWidgets.QApplication.processEvents()

        self.showMassProperties()

    def recalculateInitialBodyState(self):

        App.Console.PrintMessage(
            "Recalculating initial body state...\n"
        )

        self.assistantButtonYes.hide()
        self.assistantButtonNo.hide()

        self.assistantStatus.setText(
            "<b>Step 3 of 6</b><br><br>"
            "⏳ Recalculating the initial body state..."
        )

        QtWidgets.QApplication.processEvents()

        self.showInitialBodyState()

    def setUiInitialValues(self):
        self.form.TimeStartSpinBox.setProperty("rawValue", self.simFeaturePy.aTimeStart.Value)
        self.form.TimeEndSpinBox.setProperty("rawValue", self.simFeaturePy.bTimeEnd.Value)
        self.form.TimeStepOutputSpinBox.setProperty(
            "rawValue", self.simFeaturePy.cTimeStepOutput.Value
        )
        self.form.GlobalErrorToleranceSpinBox.setProperty(
            "rawValue", self.simFeaturePy.fGlobalErrorTolerance
        )
        self.setFrameValue(0)
        self.form.FramesPerSecondSpinBox.setValue(self.simFeaturePy.jFramesPerSecond)

    def setSpinboxPrecision(self, spinbox, precision, unit=App.Units.TimeSpan):
        q = App.Units.Quantity()
        q.Unit = unit
        q.Format = {"Precision": precision}
        spinbox.setProperty("value", q)

    def accept(self):
        self.deactivate()
        UtilsAssembly.restoreAssemblyPartsPlacements(self.assembly, self.initialPlcs)
        App.closeActiveTransaction()
        return True

    def reject(self):
        self.deactivate()
        App.closeActiveTransaction(True)
        return True

    def deactivate(self):
        self.animationTimer.stop()
        try:
            self._stopSwing(restore=True)
        except Exception:
            pass
        self.simFeaturePy.Proxy.setMotionsChangedCallback(None)
        if Gui.Control.activeDialog():
            Gui.Control.closeDialog()

    def onTimeStartChanged(self, quantity):
        self.simFeaturePy.aTimeStart = self.form.TimeStartSpinBox.property("rawValue")

    def onTimeEndChanged(self, quantity):
        self.simFeaturePy.bTimeEnd = self.form.TimeEndSpinBox.property("rawValue")

    def onTimeStepOutputChanged(self, quantity):
        self.simFeaturePy.cTimeStepOutput = self.form.TimeStepOutputSpinBox.property("rawValue")

    def onGlobalErrorToleranceChanged(self, quantity):
        self.simFeaturePy.fGlobalErrorTolerance = self.form.GlobalErrorToleranceSpinBox.property(
            "rawValue"
        )

    def onItemDoubleClicked(self, item):
        row = self.form.motionList.row(item)
        if row < len(self.simFeaturePy.Group):
            motion = self.simFeaturePy.Group[row]
            motion.ViewObject.Proxy.openEditDialog()
            self.onMotionsChanged()

    def createSimulationObject(self):
        sim_group = UtilsAssembly.getSimulationGroup(self.assembly)
        self.simFeaturePy = sim_group.newObject("App::FeaturePython", "Simulation")
        Simulation(self.simFeaturePy)
        ViewProviderSimulation(self.simFeaturePy.ViewObject)

    def createMotionObject(self, motionType, joint, formula):
        motion = self.assembly.newObject("App::FeaturePython", "Motion")
        Motion(motion, motionType, joint, formula)
        ViewProviderMotion(motion.ViewObject)

        listOfMotions = self.simFeaturePy.Group
        listOfMotions.append(motion)
        self.simFeaturePy.Group = listOfMotions

    def onMotionsChanged(self):
        self.form.motionList.clear()
        for motion in self.simFeaturePy.Group:
            self.form.motionList.addItem(motion.Label)

    def runKinematics(self):
        self.assembly.generateSimulation(self.simFeaturePy)
        nFrms = self.assembly.numberOfFrames()
        self.form.frameSlider.setMaximum(nFrms - 1)
        self.setFrameValue(nFrms - 1)
        self.form.groupBox_player.show()

    def onFrameChanged(self, val):
        self.assembly.updateForFrame(val)
        self.form.FrameLabel.setText(translate("Assembly", "Frame" + " " + str(val)))
        time = float(val * self.simFeaturePy.cTimeStepOutput)
        self.form.FrameTimeLabel.setText(f"{time:.2f} s")

    def onFramesPerSecondChanged(self):
        self.simFeaturePy.jFramesPerSecond = self.form.FramesPerSecondSpinBox.value()

    def playBackward(self):
        pass

    def animationTimerStartForward(self):
        self.direction = 1
        self.animationTimerStart()

    def animationTimerStartBackward(self):
        self.direction = -1
        self.animationTimerStart()

    def animationTimerStart(self):
        self.animationTimer.stop()
        self.currentFrm = self.form.frameSlider.value()
        self.startFrm = 1
        self.endFrm = self.form.frameSlider.maximum()
        if self.startFrm >= self.endFrm:
            return

        self.fps = self.simFeaturePy.jFramesPerSecond
        self.deltaTime = 1.0 / self.fps
        self.startTime = time.time()
        self.index = self.currentFrm
        self.animationTimer.setInterval(self.deltaTime * 1000)  # ms
        self.animationTimer.start()

    def playAnimation(self):
        range_ = self.endFrm - self.startFrm
        offset = self.currentFrm - self.startFrm
        count = int((time.time() - self.startTime) / self.deltaTime)
        self.index = ((self.direction * count + offset) % range_) + self.startFrm
        self.setFrameValue(self.index)

    def displayLastFrame(self):
        nFrms = self.assembly.numberOfFrames()
        self.setFrameValue(nFrms - 1)

    def stepBackward(self):
        self.animationTimer.stop()

        nextFrm = self.form.frameSlider.value() - 1
        if nextFrm < 1:
            nextFrm = self.form.frameSlider.maximum()  # wraparound
        self.setFrameValue(nextFrm)

    def stepForward(self):
        self.animationTimer.stop()

        nextFrm = self.form.frameSlider.value() + 1
        if nextFrm > self.form.frameSlider.maximum():
            nextFrm = 1  # wraparound
        self.setFrameValue(nextFrm)

    def setFrameValue(self, val):
        if val < 1:
            val = 1
        if val > self.form.frameSlider.maximum():
            val = self.form.frameSlider.maximum()

        self.form.frameSlider.setValue(val)

    def stopAnimation(self):
        self.animationTimer.stop()

    # Swing simulation inside FreeCAD

    def _hideSwingWidgets(self):
        try:
            self._stopSwing(restore=True)
        except Exception:
            pass
        w = getattr(self, "swingWidget", None)
        if w is not None:
            w.hide()

    def _buildSwingModel(self):
        """Collect SI parameters from the real FreeCAD body at its CURRENT pose."""
        body = self.movingBody
        axis = self._canonicalAxis(self.currentAxis)
        pivot = self.currentOrigin
        mat = getattr(self, "_chosenMaterial", None)
        density = mat[0] if mat else getattr(self, "bodyDensity", None)
        if density is None:
            raise RuntimeError("no density known - confirm the material first")

        shape = body.Shape
        mass = shape.Volume * density                      # mm^3 * kg/mm^3 = kg
        try:
            M = shape.MatrixOfInertia                      # about the CoM, global axes
        except Exception:
            M = shape.Solids[0].MatrixOfInertia
        k = density * 1e-6                                 # kg/mm^3 * mm^5 -> kg m^2
        J = [[M.A11 * k, M.A12 * k, M.A13 * k],
             [M.A21 * k, M.A22 * k, M.A23 * k],
             [M.A31 * k, M.A32 * k, M.A33 * k]]
        a = (axis.x, axis.y, axis.z)
        I_axis = sum(a[i] * J[i][j] * a[j] for i in range(3) for j in range(3))

        com = shape.CenterOfMass
        g = self.gravity_vector
        c = self.swingDampSpin.value()
        dyn = PendulumDynamics(
            mass, I_axis, a,
            (pivot.x / 1000.0, pivot.y / 1000.0, pivot.z / 1000.0),
            (com.x / 1000.0, com.y / 1000.0, com.z / 1000.0),
            (g.x, g.y, g.z), 9.81, c)
        try:
            dyn.omega = float(self.swingOmegaSpin.value())   # initial angular velocity
        except Exception:
            dyn.omega = 0.0
        return dyn, axis, App.Vector(pivot.x, pivot.y, pivot.z), com, mass, I_axis

    def toggleSwing(self):
        if getattr(self, "_swingRunning", False):
            self._stopSwing(restore=True)
        else:
            self._startSwing()

    def _startSwing(self):
        import math
        try:
            dyn, axis, pivot, com, mass, I_axis = self._buildSwingModel()
        except Exception as e:
            self.swingStatus.setText(f"⚠️ Cannot start: {e}")
            App.Console.PrintError(f"[Swing] {e}\n")
            return
        if dyn.arm < 1e-6 or math.hypot(dyn.A, dyn.B) < 1e-12 or dyn.Ip <= 0:
            self.swingStatus.setText(
                "⚠️ Gravity gives no torque (CoM on the axis, or gravity parallel to it).")
            return

        eq = dyn.stable_equilibrium()
        # offset of the start pose from the stable equilibrium, in (-pi, pi]
        off = math.atan2(math.sin(-eq), math.cos(-eq))
        if abs(off) < math.radians(0.05) and abs(dyn.omega) < 1e-12:
            self.swingStatus.setText(
                "⚠️ The pendulum is hanging at rest - it will not move. "
                "Go back to the tilt step and set a start angle.")
            return

        self._swingDyn = dyn
        self._swingAxis = axis
        self._swingPivot = pivot
        self._swingBasePlacement = App.Placement(self.movingBody.Placement)
        self._swingStartAngle = self._hangingAngle(pivot, axis, com)
        self._swingE0 = dyn.energy()
        self._swingLast = time.time()
        self._swingRunning = True
        #  trajectory recording on a fixed time grid
        self._swingLog = []
        self._swingRecDt = float(self.swingRecSpin.value())
        self._swingTEnd = float(self.swingTimeSpin.value())
        self._swingReachedEnd = False
        self._swingW0 = float(dyn.omega)
        self._swingV0 = (com.x - pivot.x, com.y - pivot.y, com.z - pivot.z)   # pivot -> CoM [mm]
        dyn._rec_k = 0
        self._recordSample(dyn)

        T = dyn.small_angle_period()
        App.Console.PrintMessage(
            "[Swing] m=%.6g kg, I_axis(CoM)=%.6g kg m^2, d=%.6g m, I_pivot=%.6g kg m^2, "
            "damping=%.4g N m s\n[Swing] small-angle period T = %s s, start offset from "
            "hanging = %.2f deg\n" % (
                mass, I_axis, dyn.arm, dyn.Ip, dyn.c,
                ("%.4f" % T) if T else "n/a", math.degrees(-off)))

        if not hasattr(self, "swingTimer"):
            self.swingTimer = QtCore.QTimer()
            self.swingTimer.timeout.connect(self._swingTick)
        self.swingTimer.start(33)
        self.swingButton.setText("⏹ Stop Swing")
        self.swingDampSpin.setEnabled(False)
        self.swingOmegaSpin.setEnabled(False)
        self.swingTimeSpin.setEnabled(False)
        self.swingRecSpin.setEnabled(False)

    def _swingTick(self):
        import math
        dyn = getattr(self, "_swingDyn", None)
        if dyn is None or not getattr(self, "_swingRunning", False):
            return
        now = time.time()
        dt = (now - self._swingLast) * self.swingSpeedSpin.value()
        self._swingLast = now
        dt = min(dt, 0.25)                      # don't jump after a UI stall
        t_end = getattr(self, "_swingTEnd", 0.0)
        if t_end > 0:
            dt = min(dt, max(t_end - dyn.time, 0.0))
        dyn.advance(dt, rec_dt=getattr(self, "_swingRecDt", None), on_sample=self._recordSample)

        rot = App.Rotation(self._swingAxis, math.degrees(dyn.theta))
        about_pivot = App.Placement(App.Vector(0, 0, 0), rot, self._swingPivot)
        self.movingBody.Placement = about_pivot.multiply(self._swingBasePlacement)
        try:
            self.doc.recompute()
        except Exception:
            pass
        self.updateGravityArrow()

        ang = math.degrees(dyn.theta)
        if self._swingStartAngle is not None:
            ang += self._swingStartAngle
        self.swingStatus.setText(
            "t = %.2f s   angle from hanging = %.1f°   ω = %.2f rad/s" % (
                dyn.time, ang, dyn.omega))
        if t_end > 0 and dyn.time >= t_end - 1e-9:
            self._swingReachedEnd = True
            self._stopSwing(restore=True)
            last = getattr(self, "_lastExportPath", None)
            if last and last.lower().endswith(".xlsx") and os.path.exists(last):
                if self._appendTrajectoryToWorkbook(last):
                    self.swingStatus.setText("Trajectory added to %s" % os.path.basename(getattr(self, "_lastExportPath", last)))
                else:
                    self.swingStatus.setText("Swing recorded, but the workbook could not be updated.")
            else:
                self.swingStatus.setText(
                    "Swing recorded (%d points). Press 'Export Calculations' to put it in the workbook." % len(self._swingLog))

    def _stopSwing(self, restore=True):
        was = getattr(self, "_swingRunning", False)
        self._swingRunning = False
        t = getattr(self, "swingTimer", None)
        if t is not None:
            t.stop()
        if not was:
            return
        dyn = getattr(self, "_swingDyn", None)
        if dyn is not None and dyn.c == 0.0:
            e0 = self._swingE0
            drift = (dyn.energy() - e0) / abs(e0) if abs(e0) > 1e-12 else 0.0
            App.Console.PrintMessage(
                "[Swing] stopped at t=%.2f s; relative energy drift (undamped) = %.2e\n"
                % (dyn.time, drift))
        if restore and getattr(self, "_swingBasePlacement", None) is not None:
            self.movingBody.Placement = self._swingBasePlacement
            try:
                self.doc.recompute()
            except Exception:
                pass
            self.updateGravityArrow()
        self.swingButton.setText("▶ Simulate Swing in FreeCAD")
        self.swingDampSpin.setEnabled(True)
        self.swingOmegaSpin.setEnabled(True)
        self.swingTimeSpin.setEnabled(True)
        self.swingRecSpin.setEnabled(True)
        try:
            self.swingSaveButton.setEnabled(len(getattr(self, '_swingLog', [])) > 1)
        except Exception:
            pass

    def _recordSample(self, dyn):
        """Store one row of the trajectory (called on the record grid)."""
        import math
        ang = math.degrees(dyn.theta)
        if self._swingStartAngle is not None:
            ang += self._swingStartAngle
        eq = dyn.stable_equilibrium()
        ke = 0.5 * dyn.Ip * dyn.omega ** 2
        pe = dyn.potential(dyn.theta) - dyn.potential(eq)
        e_tot = ke + pe
        alpha = dyn._acc(dyn.theta, dyn.omega)
        a = dyn.a
        v0 = self._swingV0
        cth, sth = math.cos(dyn.theta), math.sin(dyn.theta)
        axv = (a[1] * v0[2] - a[2] * v0[1], a[2] * v0[0] - a[0] * v0[2], a[0] * v0[1] - a[1] * v0[0])
        adv = a[0] * v0[0] + a[1] * v0[1] + a[2] * v0[2]
        pv = self._swingPivot
        com = [pv.x + v0[0] * cth + axv[0] * sth + a[0] * adv * (1 - cth),
               pv.y + v0[1] * cth + axv[1] * sth + a[1] * adv * (1 - cth),
               pv.z + v0[2] * cth + axv[2] * sth + a[2] * adv * (1 - cth)]
        self._swingLog.append([dyn.time, ang, dyn.omega, alpha, ke, pe, e_tot] + com)

    def _trajHeads(self):
        return ["Time (s)", "Angle from hanging (deg)", "Angular velocity (rad/s)",
                "Angular acceleration (rad/s^2)", "Kinetic energy (J)", "Potential energy (J)",
                "Total energy (J)",
                "CoM X (mm)", "CoM Y (mm)", "CoM Z (mm)"]

    def _defaultTrajName(self, ext=".xlsx"):
        try:
            name = App.ActiveDocument.Label
        except Exception:
            name = ""
        name = re.sub(r'[\\/:*?"<>|]+', "", str(name)).strip()
        return f"{name} swing trajectory{ext}" if name else f"swing trajectory{ext}"

    def _addTrajectorySheets(self, wb, use_active=False):
        """Add the 'Trajectory' and 'Parameters' sheets (recorded swing) to an
        openpyxl workbook. use_active=True renames the empty first sheet."""
        from openpyxl.styles import Font, Alignment, Border, Side, PatternFill
        log = self._swingLog
        dyn = self._swingDyn
        for nm in ("Trajectory", "Parameters"):
            if nm in wb.sheetnames:
                del wb[nm]
        if use_active:
            ws = wb.active
            ws.title = "Trajectory"
        else:
            ws = wb.create_sheet("Trajectory")
        f_n = Font(name="Arial", size=10)
        f_b = Font(name="Arial", size=10, bold=True)
        grey = PatternFill("solid", fgColor="E7E6E6")
        inp = PatternFill("solid", fgColor="FFF2CC")
        line = Border(bottom=Side(style="thin", color="7F7F7F"))
        heads = self._trajHeads() + ["DAP3D angle (deg)", "FreeCAD - DAP3D (deg)"]
        for j, h in enumerate(heads, 1):
            c = ws.cell(1, j, h)
            c.font = f_b
            c.fill = grey
            c.border = line
            c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        ws.row_dimensions[1].height = 42
        fmts = ["0.000", "0.0000", "0.0000", "0.000", "0.000000", "0.000000", "0.000000",
                "0.000", "0.000", "0.000"]
        n = len(log)
        for i, row in enumerate(log, 2):
            for j, v in enumerate(row, 1):
                c = ws.cell(i, j, v)
                c.font = f_n
                c.number_format = fmts[j - 1]
            c = ws.cell(i, 11)
            c.fill = inp
            c.font = f_n
            c.number_format = "0.0000"
            d = ws.cell(i, 12, '=IF(K%d="","",B%d-K%d)' % (i, i, i))
            d.font = f_n
            d.number_format = "0.0000"
        for j in range(1, 13):
            ws.column_dimensions[chr(64 + j)].width = 17
        ws.freeze_panes = "B2"
        ps = wb.create_sheet("Parameters")
        T0 = dyn.small_angle_period() or 0.0
        items = [
            ("Mass", dyn.m, "kg"), ("Inertia about pivot axis", dyn.Ip, "kg m^2"),
            ("Pivot-to-CoM distance", dyn.arm, "m"), ("Damping coefficient", dyn.c, "N m s/rad"),
            ("Start angle from hanging", (self._swingStartAngle or 0.0), "deg"),
            ("Initial angular velocity", self._swingW0, "rad/s"),
            ("Gravity", dyn.g, "m/s^2"),
            ("Joint axis (x, y, z)", "%.4f, %.4f, %.4f" % tuple(dyn.a), ""),
            ("Gravity direction (x, y, z)", "%.4f, %.4f, %.4f" % tuple(dyn.gh), ""),
            ("Small-angle period", T0, "s"),
            ("Record step", self._swingRecDt, "s"),
            ("Recorded time", log[-1][0], "s"),
        ]
        for j, h in enumerate(["Parameter", "Value", "Unit"], 1):
            c = ps.cell(1, j, h)
            c.font = f_b
            c.fill = grey
            c.border = line
        for i, (a_, v_, u_) in enumerate(items, 2):
            ps.cell(i, 1, a_).font = f_n
            c = ps.cell(i, 2, v_)
            c.font = f_n
            if isinstance(v_, float):
                c.number_format = "0.000000"
            ps.cell(i, 3, u_).font = f_n
        r0 = len(items) + 4
        ps.cell(r0, 1, "Comparison with DAP3D").font = f_b
        rng = "Trajectory!L2:L%d" % (n + 1)
        ps.cell(r0 + 1, 1, "Largest |difference| (deg)").font = f_n
        ps.cell(r0 + 1, 2, '=IF(COUNT(%s)=0,"no DAP3D data",MAX(MAX(%s),-MIN(%s)))' % (rng, rng, rng)).font = f_n
        ps.cell(r0 + 2, 1, "RMS difference (deg)").font = f_n
        ps.cell(r0 + 2, 2, '=IF(COUNT(%s)=0,"no DAP3D data",SQRT(SUMSQ(%s)/COUNT(%s)))' % (rng, rng, rng)).font = f_n
        ps.cell(r0 + 1, 2).number_format = "0.000"
        ps.cell(r0 + 2, 2).number_format = "0.000"
        ps.column_dimensions["A"].width = 32
        ps.column_dimensions["B"].width = 22
        ps.column_dimensions["C"].width = 12

    def _haveSwingLog(self):
        log = getattr(self, "_swingLog", None)
        return bool(log) and len(log) > 1 and getattr(self, "_swingDyn", None) is not None

    def _saveSwingTrajectory(self, prompt=True, path=None):
        """Write the recorded swing to its own Excel workbook (CSV if openpyxl is missing).
        The normal route is the calculations export, which holds the trajectory too."""
        if not self._haveSwingLog():
            self.swingStatus.setText("Run the swing first, then save its trajectory.")
            return
        log = self._swingLog
        try:
            import openpyxl
            have_xlsx = True
        except Exception:
            have_xlsx = False
        default = self._defaultTrajName(".xlsx" if have_xlsx else ".csv")
        if path is None:
            filt = "Excel workbook (*.xlsx);;CSV (*.csv)" if have_xlsx else "CSV (*.csv)"
            path, _ = QtWidgets.QFileDialog.getSaveFileName(None, "Save swing trajectory", default, filt)
        if not path:
            return
        if path.lower().endswith(".xlsx") and not have_xlsx:
            path = path[:-5] + ".csv"
        path = self._writablePath(path)
        if path is None:
            return
        try:
            if path.lower().endswith(".xlsx"):
                from openpyxl import Workbook
                wb = Workbook()
                self._addTrajectorySheets(wb, use_active=True)
                wb.save(path)
            else:
                with open(path, "w", newline="", encoding="utf-8-sig") as f:
                    f.write("sep=,\r\n")
                    w = csv.writer(f)
                    w.writerow(self._trajHeads())
                    for row in log:
                        w.writerow(["%.10g" % v for v in row])
            App.Console.PrintMessage(
                "[Swing] trajectory saved to %s  (%d rows, step %.4g s, %.3g s)\n"
                % (path, len(log), self._swingRecDt, log[-1][0]))
            self.swingStatus.setText("Trajectory saved: %s" % os.path.basename(path))
        except Exception as e:
            App.Console.PrintError("[Swing] could not save the trajectory: %s\n" % e)
            self.swingStatus.setText("Could not save the trajectory: %s" % e)

    def _appendTrajectoryToWorkbook(self, path):
        """Put the recorded swing into an already exported workbook (sheets
        'Trajectory' and 'Parameters'), replacing older copies of them."""
        try:
            from openpyxl import load_workbook
            wb = load_workbook(path)
            self._addTrajectorySheets(wb, use_active=False)
            target = self._writablePath(path)
            if not target:
                return False
            wb.save(target)
            self._lastExportPath = target
            App.Console.PrintMessage("[Swing] trajectory added to %s (sheets 'Trajectory' and 'Parameters')\n" % target)
            return True
        except Exception as e:
            App.Console.PrintError("[Swing] could not add the trajectory to the workbook: %s\n" % e)
            return False

    def _writeExportWorkbook(self, path, rows):
        """Calculations export as an Excel workbook: sheet 'Simulation calculations',
        plus 'Trajectory' and 'Parameters' when a swing has been recorded."""
        from openpyxl import Workbook
        from openpyxl.styles import Font, Alignment, PatternFill, Border, Side
        wb = Workbook()
        ws = wb.active
        ws.title = "Simulation calculations"
        f_n = Font(name="Arial", size=10)
        f_b = Font(name="Arial", size=10, bold=True)
        grey = PatternFill("solid", fgColor="E7E6E6")
        line = Border(bottom=Side(style="thin", color="7F7F7F"))
        prev_section = False
        widths = {}
        for r, row in enumerate(rows, 1):
            is_section = len(row) == 1 and isinstance(row[0], str)
            for c_, v in enumerate(row, 1):
                cell = ws.cell(r, c_, v)
                cell.font = f_b if (is_section or r == 1) else f_n
                if prev_section and not is_section:
                    cell.font = f_b
                    cell.fill = grey
                    cell.border = line
                    cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
                if isinstance(v, float):
                    cell.number_format = "General"
                if not is_section:
                    widths[c_] = max(widths.get(c_, 8), min(len(str(v)) + 2, 34))
            if row:
                prev_section = is_section
            else:
                prev_section = False
        for c_, wdt in widths.items():
            ws.column_dimensions[chr(64 + c_)].width = max(wdt, 14)
        ws.column_dimensions["A"].width = max(ws.column_dimensions["A"].width or 0, 26)
        if self._haveSwingLog():
            self._addTrajectorySheets(wb, use_active=False)
        wb.save(path)

    def saveMatlabCheckScript(self):
        """Write a stand-alone MATLAB script that integrates the SAME equation of
        motion with ode45, to cross-check FreeCAD and DAP3D results."""
        import math
        try:
            dyn, axis, pivot, com, mass, I_axis = self._buildSwingModel()
        except Exception as e:
            App.Console.PrintError(f"[MATLAB check] {e}\n")
            return
        path, _ = QtWidgets.QFileDialog.getSaveFileName(
            None, "Save MATLAB check script", "pendulum_check.m", "MATLAB (*.m)")
        if not path:
            return
        T = dyn.small_angle_period() or 1.0
        ang0 = self._hangingAngle(pivot, axis, com)
        ang0 = 0.0 if ang0 is None else ang0
        v = lambda t: "[%.12g %.12g %.12g]" % tuple(t)
        text = f"""% pendulum_check.m  -  generated by the FreeCAD Simulation Assistant
% Independent check of the pendulum motion (single fixed axis, SI units).
% Ip*theta'' = tau(theta) - c*theta',  tau = m*g*a.(r_perp(theta) x g_hat)
clear; clc;
m   = {mass:.12g};            % mass [kg]
Iax = {I_axis:.12g};          % inertia about CoM, about the axis [kg m^2]
a   = {v(dyn.a)};             % joint axis (unit, right-hand rule)
r0  = {v(dyn.r0)};            % pivot -> CoM, perpendicular to axis [m]
gh  = {v(dyn.gh)};            % gravity direction (unit)
g   = 9.81;  c = {dyn.c:.12g};   % gravity, viscous damping [N m s]
ang0 = {ang0:.12g};          % start angle from hanging [deg]
w0   = {dyn.omega:.12g};      % initial angular velocity about a [rad/s]
Ip  = Iax + m*norm(r0)^2;     % parallel-axis theorem
tau = @(th) m*g*dot(a, cross(r0*cos(th) + cross(a,r0)*sin(th), gh));
f   = @(t,y) [y(2); (tau(y(1)) - c*y(2))/Ip];
tEnd = {max(5*T, (math.log(1000.0)*2.0*dyn.Ip/dyn.c) if dyn.c > 0 else 0):.6g};   % 5 periods, or until the swing has decayed to 0.1 % if damped
opts = odeset('RelTol',1e-10,'AbsTol',1e-12);
[t,y] = ode45(f,[0 tEnd],[0;w0],opts);
angle = ang0 + rad2deg(y(:,1));
fprintf('Ip = %.6g kg m^2, small-angle period = %.4f s\\n', Ip, {T:.12g});
plot(t, angle, 'LineWidth',1.5); grid on;
xlabel('time [s]'); ylabel('angle from hanging [deg]');
title('Pendulum check (ode45)');
"""
        try:
            with open(path, "w", encoding="utf-8") as f:
                f.write(text)
            App.Console.PrintMessage(f"[MATLAB check] saved {path}\n")
            self.swingStatus.setText("MATLAB check script saved.")
        except Exception as e:
            App.Console.PrintError(f"[MATLAB check] could not save: {e}\n")

    def goBackStep(self):
        """Go back to the previous step"""

        # Setup steps (gravity -> tilt -> material) come before the axis step
        _stage = getattr(self, "setupStage", 0)
        if _stage == 1:
            self.analyseAssembly()
            return
        if _stage == 2:
            self.showGravitySetup()
            return
        if _stage == 3:
            self.showTiltSetup()
            return
        if getattr(self, "currentStep", 0) == 1:
            self.showMaterialSetup()
            return

        if not hasattr(self, 'currentStep') or self.currentStep <= 0:
            App.Console.PrintMessage("Already at first step.\n")
            return

        self.currentStep -= 1

        App.Console.PrintMessage(f"Going back to Step {self.currentStep}\n")

        # Re-display the previous step
        if self.currentStep == 0:
            self.analyseAssembly()
        elif self.currentStep == 1:
            self.highlightDrivingAxis()
        elif self.currentStep == 2:
            self.showInitialBodyState()
        elif self.currentStep == 3:
            self.showMassProperties()
        elif self.currentStep == 4:
            # Step 4 is only a confirmation screen, so go back to the
            # mass properties screen instead.
            self.currentStep = 3
            self.showMassProperties()
        elif self.currentStep == 5:
            self.showJointProperties()

        self.updateBackButtonState()

    def updateBackButtonState(self):
        """Enable or disable the back button based on current step"""
        if not hasattr(self, 'currentStep'):
            self.currentStep = 0
        self.backButton.setEnabled(
            self.currentStep > 0 or getattr(self, "setupStage", 0) > 0
        )

    def addMotionClicked(self):
        dialog = MotionEditDialog(self.assembly)
        if dialog.exec_():
            self.createMotionObject(dialog.motionType, dialog.joint, dialog.formula)

    # Taskbox keyboard event handler
    def eventFilter(self, watched, event):
        if self.form is not None and watched == self.form.motionList:
            if event.type() == QtCore.QEvent.ShortcutOverride:
                if event.key() == QtCore.Qt.Key_Delete:
                    event.accept()
                    return True  # Indicate that the event has been handled
                return False

            elif event.type() == QtCore.QEvent.KeyPress:
                if event.key() == QtCore.Qt.Key_Delete:
                    self.deleteSelectedMotions()
                    return True  # Consume the event

        return super().eventFilter(watched, event)

    def deleteSelectedMotions(self):
        selected_indexes = self.form.motionList.selectedIndexes()
        sorted_indexes = sorted(selected_indexes, key=lambda x: x.row(), reverse=True)
        for index in sorted_indexes:
            row = index.row()
            if row < len(self.simFeaturePy.Group):
                motion = self.simFeaturePy.Group[row]
                # First remove the link from the viewObj
                self.simFeaturePy.Group.remove(motion)
                # Delete the object
                motion.Document.removeObject(motion.Name)


if App.GuiUp:
    Gui.addCommand("Assembly_CreateSimulation", CommandCreateSimulation())
