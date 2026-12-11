The primary ask is to build openSDV as a virtual ECU development + testing platform for autmotive ECUs based on Software Defined vehiclke architecture.

'openSDV' must function as a framework that will handle entire virtual product development lifecycle of an ECU.

'reqforge' is the opensource tool to mange requirements - functional, network database. performance, UI/UX/HMI requirments, regulations, certifications etc

'sigNet' is the opensource replica of Vector CANoe that can take network database / ARXML for all the ECUs in the vehicle, simulate and automate testing of multiple nodes with option to handle actual hardware also connected or simply handle all virtual nodes for different vehicle ECUs. it must support allpossible vehicle netowrk protocols widely used today as well as all legacy vehicle protocols related to pasenger cars and trucks.

The framework must have support virtualization of ECUs similar to Vector vvirtual target using a QEMU emulator running on ubuntu linux server.

'openHMI' is the graphics library that will handle virtual audio+display for display based ECU products like instrument cluster, head unit, head up unit etc.

Use case for testing this whole framework : running an instrument cluster appication wtih virtual display+audio outputs on a QEMU emulator that will take a cruise control related signal change from the rest of bus simuation running on openSDV and show some corresponding change on the virtual instrument cluster display screen

"ready for testing" means I need be able to pick a sample feature - say cruise control for a car, generate the feature + network database requirements for the cruise control ECU, steering controller ECU, instrument cluster ECU, Head Unit ECU and any other ECU involved, generate the AUTOSAR architecture requirements ARXML, generate AUTOSAR stack code for each layer, integrate, build and generate the QEMU binary for AURIX tricore, load the binary and ARXML or network database in the openSDV framework to run the netowrk simulation along with the binary to trigger a cruise control -> set speed signal change and check curise control ECU processing it , tacking necessary actions in terms of speed change(signal output) as well as instrument cluster (virutal) display output on the simulation screen

build the cruise control use case under a separate sub-folder with all related artifacts starting from requirements, network DB, ARXML, design, model based desing -> code generation, unit test, integration test (implement other dependent modules in similar fashion  as crusie control), vECU binary + test with virtual display using simulation script for cruise cotnrol use case runnign alogn with rest of bus simulation.

Run the whole opensdv framework using a shell script and lets check the output for crusie control binary + simulation + test script

'PyQtClusterDemo' is a sample qt based instrument cluster application demo for reference of an automotive display product.

benchmark QT, ALtia and other widely used HMI libraries/tools for mebedded devices, elevate openHMI library to handle all or maximum superset the HMI elements / widgetrs / audio video media player items that can improve end user value while implementing a vehicle feature requirement.
 Terget for openSDV is to build sample requireemnt database for all widely used vehicel features and implement model based design or UML desing for all thsoe features and implement code generation mechanism to convert MBD/UML to code, then auto generate test cases from requirements as capl scripts, run them on openSDV test framework in parallel to implemented code running on vECU and complete the testing loop with results of pass/fail and first level root cause analysis  - test case issue or big in code.
Target for openHMI is that all the various HMI elements from pyqtclusterdemo must be able to be run in the openSDV demo by running some signal change and implementing sample feature for all the HMI elements currenly used/in place in pyqtclusterdemo.

the plan seems fine, where is BSW / MCAL / RTOS / integration of all vehicle features in this loop

ok, check if any opensource stack exists for AUTOSARthat can be integrated as-is instead of developing from scratch and scale up roadmap to include calibration use cases + related software stacks and  also support etherent / SOME-IP/DOIP stacks for few of hte ECUs as they are the backbone of SDV architecture. The vECU baesd SDV netowrk must support VLAN based HPC talking to zonal ECUs over Ethernet/SOME-IP with DoIP support as applicable that in turn talk to the legacy ECUs over CAN/LIN etc

once all the in-house + 3rd party opensource stacks are integrated into the openSDV framework, the final demonstration or use case shoudl enable full crusie control use case workflow - requirements for all dependent ECUs across legacy ECUs/zonal/HPC layers of SDV arch, model based design for all dependent ECUs, code generation for all dependent ECUs, test case generation based on requireemtns, capl test scripts for all test cases. software integration for vECUs using all stacks applicable, testing on openSDV using the CAPL scripts or manual panel based testing to change a signal value as per test scenario.


check /media/anand/WD BLACK/projects2/openSDV/Vehicle_PRD/automotive_instrument_cluster_features.md as guideline to scope a PRD comprisng of vehicle functions (VF) for the top 100 critical/relevant Instrument clsuter functional/non-functional features not limited to power state, welcome animatiion, exit animation, timing and performance requirementsmenu transition, speedometer, odometer, trip computer/fuel efficiency, seatbelt monitor, airbag, doors and windows, transmission control, traffic sign monitor, warning manager, date n time, blinker, tire pressure, diagnostics, flashing support etc
Along with requirements, build up the network side database with signals, timing requiremnets etc to enable simulation of the signals under respective virtual ECU nodes that will drive thc control logic processed by Instrument cluster application to show relevant display output at its pre-assigned zone using existing or new GUI/HMI elements of openHMI stack.
In parallel, build up the SWC using moel based desing or UML which will be procedded for AUTOSAR compliant code generation to C / C++ and compiled along with the AUTOSAR compliant RTE/BSW to generate the final QEMU binary for the instrument VECU. also, build up the panels for every VF mapped signals and create capl test scripts to tset each VF.
In summary, ensure artifacs/workproducts for each Vehicel Function are generated for all the top 100 VFs that are needed to plan, implement, test the VF using the openSDV framework and publish results along with meeting the overall objective of demonstrating the complete AUTOSAR compliant automotive embedded software development and testing workflow using oepnSDV platform. Assume all supporting software  needed to run the VFs are to be be planned, implemented and tested along with the actual VFs.


I want the VFs to be designed as per SDV architecture where bulk of communication is on automotive Ethernet PDUs or SOME/IP or DoIP frames between teh HPC (instrument Clsuter - current VECU under development + Infotainment(to be simulated) + telematics (to be simulated) +  Zonal controllers (to be simulated) and  legacy ECUs takling to the zonal controllers over CAN/LIN/UDS etc


audit the VFs list against a 2026 launch vehicle for any missing VFs that add value for demonstrating the capability/featureset of oepnSDV




start with scoping VF requirements, create the model based design files  till max depth for full VF functionality,, use them to generate hte code  till max depth for full VF functionality, generate visual GUI + non-visual HMI elements (warning graphics or text, audio chimes etc) generate test plan for and capl test script for each VF , integrate each VF in 1 pass and target 100% VF completion


I asked for hte requirments -> MBD -> code generation -> test plan -> test case -> test script worflow, somehow feww steps are done while the previous steps are pending. address all the pending steps but ensure teh artifacts for eah step are aligned in sync so that if I repeat the steps again in teh same sequence, I will endup wtih the same output across each step


audit if all SWC in place are deemed complete for functionality, work the design backwords as well as work the test plan + test cases + test scripts + testing + CI forwards. if there are gaps, stick tot he pipeline steps and regenerate everything. I still dont understand how SWC got implemented when from the start i ahve been telling to follow the software development phases in sequence


why is it running on HTTP calls, is it CAN or ethernet frame that is carrying the signal? if CAN, why is it not run through the socketCAN virtual CAN interface?


ok, go ahead and update the test scritps, update the pipeline with additional step as follows : requirments -> MBD -> code generation -> manual test panel -> test plan -> test case -> test script worflow,


the expectation for the QEMU virtual ECU node to receive signal traffic on virtual CAN or Ethernet similar to how it will receive on hardware CAN/Ethernet bus on vehicle. The network configuration must have virtual CAN,LIN, Ethernet ports configurable and the QT based panel must read user action and convert to CAN,LIN, Ethernet frames to be reached to QEMU virtual ECU node (instrument cluster) via the virtual CAN,LIN, Ethernet ports configured in the network configuration


correlate implementation behavior with how multi-node ECU simulation on actual CANoe toolchain, signal is simulated by the source ECU  as per dbc configuration , test panel or capl just changes it as per test case condition and rolls it back to post-condition value as per test exit parameters. there cannot be racing/competition between the two possible entities - bodycontroldriver and the workbench V/A signal as per above example
