# 84-Transducer Levitator Simulator

A Python-based visual simulator for an 84-transducer acoustic levitation array. This tool is meant for experimenting with transducer activation patterns, control strategies, phase/duty/frequency logic, and object-position targeting before moving to hardware-level control.

## Features

- Visualizes transducers in a hex-style packing pattern
- Highlights active transducers in a different color
- Lets you move the target object with the mouse
- Supports multiple activation strategies:
  - radius-based selection
  - nearest-N selection
  - custom decoder hook
- Includes benchmark timing for control-frame generation

## Purpose

This project is intended as a development and prototyping environment for acoustic levitation control logic. It is useful for testing ideas such as:

- decoder-based activation
- localized transducer selection
- phase and duty-cycle control
- object tracking response
- packed-array geometry tuning

## Requirements

- Python 3.10 or newer
- Tkinter 

## Run

From the project folder:

```powershell
python transducer_gui.py
